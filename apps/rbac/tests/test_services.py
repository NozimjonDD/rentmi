"""RBAC xizmat qatlami (services) va seed/signal unit testlari.

Refaktordan keyingi model:
- Qat'iy xodim rollari yo'q — yagona User.role="staff" (STAFF).
  ROLE_DEFAULT_GRANTS faqat "admin" uchun; staff default hech narsa olmaydi.
- Modul-rollar UserRole orqali biriktiriladi: set_user_roles(user, role_ids)
  diff asosida — yangi rol modulning barcha permission'larini shablon sifatida
  UserPermission'ga yozadi, uzilgan rol o'sha modul grantlarini o'chiradi.
- Guard tekshiruvi FAQAT UserPermission'ga qaraydi.

Kesh: har testda LocMemCache (Redis o'rniga), setUp'da tozalanadi.
ActivityLog.objects.create mock qilinadi — manage.py test runner'ida
conftest pytest fixture'i ishlamaydi, teardown'da user FK buzilishining oldini
oladi.
"""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.rbac import services
from apps.rbac.models import (
    ActionCatalog,
    Permission,
    RbacStatus,
    Role,
    UserPermission,
    UserRole,
)

User = get_user_model()


class _NoActivityLogMixin:
    """ActivityLog.objects.create'ni mock qiladi — teardown'da user FK
    ForeignKeyViolation'ning oldini oladi (conftest fixture'ining manage.py
    test runner'i uchun ekvivalenti)."""

    def setUp(self):
        super().setUp()
        self._activity_patcher = patch("apps.common.models.ActivityLog.objects.create")
        self._activity_patcher.start()
        self.addCleanup(self._activity_patcher.stop)


# Har testda alohida, izolyatsiyalangan LocMemCache — Redis kerak emas.
_LOCMEM = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "rbac-tests",
    }
}


def _make_user(phone_number, role="staff"):
    """Xodim yaratish. post_save signal FAQAT admin'ga default grant beradi."""
    user = User(phone_number=phone_number, role=role)
    user.set_password("testpass123")
    user.save()
    return user


def _module_role(short_code):
    """Berilgan modul (Role) obyektini qaytaradi — seed'dan keyin mavjud."""
    return Role.objects.get(short_code=short_code, is_deleted=False)


def _grant(user, module, action, granted_by=None):
    """Foydalanuvchiga bitta individual permission beradi (test yordamchisi)."""
    permission = Permission.objects.get(
        role__short_code=module, action__code=action, is_deleted=False
    )
    return UserPermission.objects.create(
        user=user,
        permission=permission,
        status=RbacStatus.ACTIVE,
        granted_by=granted_by,
    )


@override_settings(CACHES=_LOCMEM)
class SeedRbacTests(_NoActivityLogMixin, TestCase):
    """seed_rbac buyrug'i idempotentligi."""

    def setUp(self):
        super().setUp()
        cache.clear()

    def test_seed_creates_catalog(self):
        call_command("seed_rbac")
        # 12 modul, 5 amal defaults.py'da belgilangan.
        self.assertEqual(Role.objects.filter(is_deleted=False).count(), 12)
        self.assertEqual(ActionCatalog.objects.filter(is_deleted=False).count(), 5)
        # Kamida bitta modul x amal permission yaratilishi kerak.
        self.assertTrue(Permission.objects.filter(is_deleted=False).exists())

    def test_seed_is_idempotent(self):
        """Ikki marta chaqirilganda dublikat yaratmaydi."""
        call_command("seed_rbac")
        roles_after_first = Role.objects.count()
        actions_after_first = ActionCatalog.objects.count()
        perms_after_first = Permission.objects.count()

        call_command("seed_rbac")
        self.assertEqual(Role.objects.count(), roles_after_first)
        self.assertEqual(ActionCatalog.objects.count(), actions_after_first)
        self.assertEqual(Permission.objects.count(), perms_after_first)

    def test_seed_permission_code(self):
        """Permission.code 'MODUL:AMAL' ko'rinishida bo'lishi."""
        call_command("seed_rbac")
        perm = Permission.objects.select_related("role", "action").filter(
            role__short_code="USERS", action__code="VIEW"
        ).first()
        self.assertIsNotNone(perm)
        self.assertEqual(perm.code, "USERS:VIEW")

    def test_seed_creates_account_types_with_defaults(self):
        """TZ 4.1.3.2 hisob turlari va default grantlari seed qilinadi."""
        from apps.users.models import EmployeeAccountType

        call_command("seed_rbac")
        codes = set(
            EmployeeAccountType.objects.filter(is_deleted=False).values_list(
                "code", flat=True
            )
        )
        self.assertTrue(
            {"admin", "staff", "moderator", "support", "call_center"} <= codes
        )

        moderator = EmployeeAccountType.objects.get(code="moderator")
        moderator_codes = {p.code for p in moderator.default_permissions.all()}
        self.assertIn("MODERATION:VIEW", moderator_codes)
        self.assertIn("CATALOGS:EDIT", moderator_codes)
        self.assertNotIn("USERS:VIEW", moderator_codes)

        call_center = EmployeeAccountType.objects.get(code="call_center")
        cc_codes = {p.code for p in call_center.default_permissions.all()}
        self.assertEqual(cc_codes, {"TICKETS:VIEW", "TICKETS:CREATE", "USERS:VIEW"})

        # staff default'siz qoladi.
        staff = EmployeeAccountType.objects.get(code="staff")
        self.assertEqual(staff.default_permissions.count(), 0)

    def test_seed_preserves_customized_type_defaults(self):
        """Admin panelda tahrirlangan default to'plamni qayta seed overwrite qilmaydi."""
        from apps.users.models import EmployeeAccountType

        call_command("seed_rbac")
        moderator = EmployeeAccountType.objects.get(code="moderator")
        custom = Permission.objects.get(
            role__short_code="AUDIT", action__code="VIEW", is_deleted=False
        )
        moderator.default_permissions.set([custom])

        call_command("seed_rbac")
        moderator.refresh_from_db()
        self.assertEqual(
            {p.code for p in moderator.default_permissions.all()}, {"AUDIT:VIEW"}
        )


@override_settings(CACHES=_LOCMEM)
class DefaultGrantSignalTests(_NoActivityLogMixin, TestCase):
    """Xodim yaratilganda default grantlar (signal) — endi faqat admin uchun."""

    def setUp(self):
        super().setUp()
        cache.clear()
        call_command("seed_rbac")

    def test_new_admin_gets_default_grants(self):
        """admin panel egasi sifatida to'liq default to'plamni oladi."""
        admin = _make_user("+998900010001", "admin")
        codes = services.get_effective_permissions(admin.id)
        self.assertIn("MODERATION:VIEW", codes)
        self.assertIn("USERS:VIEW", codes)
        self.assertIn("USERS:EXPORT", codes)
        self.assertIn("BILLING:VIEW", codes)
        # admin default'ida INTEGRATIONS yo'q (faqat superadmin).
        self.assertNotIn("INTEGRATIONS:VIEW", codes)

    def test_new_staff_gets_no_default_grants(self):
        """staff xodim default hech narsa olmaydi — rollar keyin biriktiriladi."""
        staff = _make_user("+998900010002", "staff")
        self.assertEqual(UserPermission.objects.filter(user=staff).count(), 0)
        self.assertEqual(services.get_effective_permissions(staff.id), set())

    def test_ordinary_user_gets_no_grants(self):
        """ROLE_DEFAULT_GRANTS'da yo'q rol grant olmaydi."""
        ordinary = _make_user("+998900010003", "ordinary")
        self.assertEqual(UserPermission.objects.filter(user=ordinary).count(), 0)
        self.assertEqual(services.get_effective_permissions(ordinary.id), set())


@override_settings(CACHES=_LOCMEM)
class HasPermissionTests(_NoActivityLogMixin, TestCase):
    """services.has_permission — grant bor/yo'q, superadmin bypass."""

    def setUp(self):
        super().setUp()
        cache.clear()
        call_command("seed_rbac")

    def test_grant_present_allows(self):
        staff = _make_user("+998900020001", "staff")
        _grant(staff, "MODERATION", "VIEW")
        self.assertTrue(services.has_permission(staff, "MODERATION", "VIEW"))

    def test_grant_absent_denies(self):
        staff = _make_user("+998900020002", "staff")
        _grant(staff, "MODERATION", "VIEW")
        # BILLING grant berilmagan.
        self.assertFalse(services.has_permission(staff, "BILLING", "VIEW"))

    def test_admin_has_default_grants(self):
        admin = _make_user("+998900020006", "admin")
        self.assertTrue(services.has_permission(admin, "USERS", "VIEW"))
        self.assertTrue(services.has_permission(admin, "BILLING", "DELETE"))

    def test_superadmin_bypass_by_role(self):
        """role='superadmin' hech qanday grantsiz ham hamma narsaga kiradi."""
        sa = _make_user("+998900020003", "superadmin")
        self.assertEqual(UserPermission.objects.filter(user=sa).count(), 0)
        self.assertTrue(services.has_permission(sa, "BILLING", "DELETE"))
        self.assertTrue(services.has_permission(sa, "INTEGRATIONS", "EDIT"))

    def test_superadmin_bypass_by_is_superuser(self):
        """is_superuser=True bo'lgan foydalanuvchi ham bypass."""
        su = User(phone_number="+998900020004", role="ordinary", is_superuser=True)
        su.set_password("testpass123")
        su.save()
        self.assertTrue(services.has_permission(su, "RBAC", "EDIT"))

    def test_unauthenticated_denied(self):
        """is_authenticated=False -> ruxsat yo'q."""

        class Anon:
            is_authenticated = False

        self.assertFalse(services.has_permission(Anon(), "USERS", "VIEW"))

    def test_has_module_access(self):
        staff = _make_user("+998900020005", "staff")
        _grant(staff, "MODERATION", "VIEW")
        self.assertTrue(services.has_module_access(staff, "MODERATION"))
        self.assertFalse(services.has_module_access(staff, "BILLING"))


@override_settings(CACHES=_LOCMEM)
class CacheInvalidationTests(_NoActivityLogMixin, TestCase):
    """Redis kesh invalidatsiyasi — grant o'zgargach ruxsat yangilanishi."""

    def setUp(self):
        super().setUp()
        cache.clear()
        call_command("seed_rbac")

    def test_revoking_grant_removes_permission(self):
        """UserPermission o'chirilgach ruxsat yo'qoladi (signal invalidatsiya)."""
        staff = _make_user("+998900030001", "staff")
        grant = _grant(staff, "MODERATION", "VIEW")
        self.assertTrue(services.has_permission(staff, "MODERATION", "VIEW"))

        grant.delete()  # post_delete signal keshni tozalaydi
        self.assertFalse(services.has_permission(staff, "MODERATION", "VIEW"))

    def test_adding_grant_grants_permission(self):
        """Yangi UserPermission qo'shilgach ruxsat paydo bo'ladi."""
        staff = _make_user("+998900030002", "staff")
        self.assertFalse(services.has_permission(staff, "BILLING", "VIEW"))

        _grant(staff, "BILLING", "VIEW")  # post_save signal keshni tozalaydi
        self.assertTrue(services.has_permission(staff, "BILLING", "VIEW"))

    def test_catalog_version_bump_expires_user_cache(self):
        """Katalog o'zgarishi (bump) foydalanuvchi keshini eskirtiradi."""
        staff = _make_user("+998900030003", "staff")
        # Keshni to'ldiramiz.
        services.get_effective_permissions(staff.id)
        old_version = services._catalog_version()

        services.bump_catalog_version()
        new_version = services._catalog_version()
        self.assertEqual(new_version, old_version + 1)
        # Yangi versiyada kesh kaliti boshqacha — eski kesh amalda ko'rinmaydi.
        self.assertNotEqual(
            services._user_key(staff.id),
            services.USER_KEY_TEMPLATE.format(user_id=staff.id, version=old_version),
        )

    def test_inactive_permission_not_effective(self):
        """status=INACTIVE grant effective to'plamga kirmaydi."""
        staff = _make_user("+998900030004", "staff")
        grant = _grant(staff, "MODERATION", "VIEW")
        grant.status = RbacStatus.INACTIVE
        grant.save()  # post_save signal keshni tozalaydi
        self.assertNotIn(
            "MODERATION:VIEW", services.get_effective_permissions(staff.id)
        )


@override_settings(CACHES=_LOCMEM)
class SetUserRolesTests(_NoActivityLogMixin, TestCase):
    """services.set_user_roles / get_user_role_ids — modul-rol shablonlari."""

    def setUp(self):
        super().setUp()
        cache.clear()
        call_command("seed_rbac")
        self.staff = _make_user("+998900040001", "staff")

    def test_assigning_role_applies_full_module_template(self):
        """Rol biriktirilganda modulning BARCHA permission'lari tushadi."""
        moderation = _module_role("MODERATION")
        diff = services.set_user_roles(self.staff, [moderation.id])
        self.assertEqual(diff["added"], [moderation.id])

        codes = services.get_effective_permissions(self.staff.id)
        # MODERATION moduli _ALL (VIEW/CREATE/EDIT/DELETE) — hammasi shablonda.
        self.assertIn("MODERATION:VIEW", codes)
        self.assertIn("MODERATION:CREATE", codes)
        self.assertIn("MODERATION:EDIT", codes)
        self.assertIn("MODERATION:DELETE", codes)
        # UserRole yozuvi ham yaratilishi kerak.
        self.assertEqual(services.get_user_role_ids(self.staff), {moderation.id})

    def test_removing_role_deletes_module_grants(self):
        """Rol uzilganda o'sha modulning barcha grantlari o'chadi."""
        moderation = _module_role("MODERATION")
        billing = _module_role("BILLING")
        services.set_user_roles(self.staff, [moderation.id, billing.id])
        self.assertIn(
            "MODERATION:VIEW", services.get_effective_permissions(self.staff.id)
        )

        # MODERATION'ni uzamiz, BILLING'ni saqlaymiz.
        diff = services.set_user_roles(self.staff, [billing.id])
        self.assertEqual(diff["removed"], [moderation.id])

        codes = services.get_effective_permissions(self.staff.id)
        self.assertNotIn("MODERATION:VIEW", codes)
        self.assertNotIn("MODERATION:DELETE", codes)
        # BILLING grantlari saqlanadi.
        self.assertIn("BILLING:VIEW", codes)
        self.assertEqual(services.get_user_role_ids(self.staff), {billing.id})

    def test_kept_role_individual_grants_untouched(self):
        """Saqlangan rolning individual (qo'lda tahrirlangan) grantlariga tegilmaydi."""
        moderation = _module_role("MODERATION")
        billing = _module_role("BILLING")
        services.set_user_roles(self.staff, [moderation.id, billing.id])

        # MODERATION shablonidan bitta grantni qo'lda olib tashlaymiz.
        UserPermission.objects.filter(
            user=self.staff,
            permission__role__short_code="MODERATION",
            permission__action__code="DELETE",
        ).delete()
        self.assertNotIn(
            "MODERATION:DELETE", services.get_effective_permissions(self.staff.id)
        )

        # BILLING'ni uzamiz — MODERATION'ga (saqlangan rol) tegilmasligi kerak.
        services.set_user_roles(self.staff, [moderation.id])
        codes = services.get_effective_permissions(self.staff.id)
        # Qo'lda olib tashlangan MODERATION:DELETE qaytib kelmasligi kerak.
        self.assertNotIn("MODERATION:DELETE", codes)
        # Qolgan MODERATION grantlari joyida.
        self.assertIn("MODERATION:VIEW", codes)
        self.assertIn("MODERATION:CREATE", codes)

    def test_empty_roles_clears_everything(self):
        """Bo'sh ro'yxat barcha rollar va ularning grantlarini o'chiradi."""
        moderation = _module_role("MODERATION")
        services.set_user_roles(self.staff, [moderation.id])
        services.set_user_roles(self.staff, [])
        self.assertEqual(services.get_user_role_ids(self.staff), set())
        self.assertEqual(services.get_effective_permissions(self.staff.id), set())

    def test_idempotent_reassign_no_change(self):
        """Bir xil to'plamni qayta o'rnatish diff'i bo'sh (added/removed yo'q)."""
        moderation = _module_role("MODERATION")
        services.set_user_roles(self.staff, [moderation.id])
        diff = services.set_user_roles(self.staff, [moderation.id])
        self.assertEqual(diff["added"], [])
        self.assertEqual(diff["removed"], [])

    def test_granted_by_recorded_on_role_and_grants(self):
        """granted_by UserRole va shablon UserPermission'larga yoziladi."""
        granter = _make_user("+998900040002", "superadmin")
        moderation = _module_role("MODERATION")
        services.set_user_roles(self.staff, [moderation.id], granted_by=granter)
        self.assertTrue(
            UserRole.objects.filter(
                user=self.staff, role=moderation, granted_by=granter
            ).exists()
        )
        self.assertTrue(
            UserPermission.objects.filter(
                user=self.staff,
                permission__role=moderation,
                granted_by=granter,
            ).exists()
        )


@override_settings(CACHES=_LOCMEM)
class ApplyRoleDefaultsTests(_NoActivityLogMixin, TestCase):
    """apply_role_defaults — admin default to'plami (replace)."""

    def setUp(self):
        super().setUp()
        cache.clear()
        call_command("seed_rbac")

    def test_replace_applies_admin_defaults(self):
        """replace=True admin uchun to'liq default to'plamni qayta yozadi."""
        admin = _make_user("+998900050001", "admin")
        # Qo'lda begona grant qo'shamiz — replace uni tozalashi kerak.
        _grant(admin, "INTEGRATIONS", "VIEW")

        count = services.apply_role_defaults(admin, replace=True)
        self.assertGreater(count, 0)
        codes = services.get_effective_permissions(admin.id)
        self.assertIn("USERS:VIEW", codes)
        # admin default'ida INTEGRATIONS yo'q — replace uni olib tashladi.
        self.assertNotIn("INTEGRATIONS:VIEW", codes)

    def test_apply_returns_zero_for_staff(self):
        """staff ROLE_DEFAULT_GRANTS'da yo'q — 0 qaytaradi, grant bermaydi."""
        staff = _make_user("+998900050002", "staff")
        self.assertEqual(services.apply_role_defaults(staff), 0)
        self.assertEqual(UserPermission.objects.filter(user=staff).count(), 0)

    def test_apply_returns_zero_for_unknown_role(self):
        """Oddiy foydalanuvchi rol uchun ham 0."""
        user = _make_user("+998900050003", "tenant")
        self.assertEqual(services.apply_role_defaults(user), 0)

    def test_granted_by_recorded(self):
        """granted_by berilganda yangi grantlarga yoziladi."""
        granter = _make_user("+998900050004", "superadmin")
        admin = _make_user("+998900050005", "admin")
        # Signal allaqachon default berdi (granted_by=None). replace bilan qayta.
        services.apply_role_defaults(admin, granted_by=granter, replace=True)
        self.assertTrue(
            UserPermission.objects.filter(user=admin, granted_by=granter).exists()
        )


@override_settings(CACHES=_LOCMEM)
class AccountTypeDefaultsTests(_NoActivityLogMixin, TestCase):
    """EmployeeAccountType.default_permissions — tur defaultlari signal orqali
    yaratishda va tur o'zgarganda (replace) qo'llanadi."""

    def setUp(self):
        super().setUp()
        cache.clear()
        call_command("seed_rbac")
        from apps.users.models import EmployeeAccountType

        self.content_mod = EmployeeAccountType.objects.create(
            code="content_mod", label="Kontent moderator", sort_order=10
        )
        self.content_mod.default_permissions.set(
            Permission.objects.filter(
                role__short_code="MODERATION", is_deleted=False
            )
        )

    def test_new_employee_gets_account_type_defaults(self):
        """Yangi xodim turining default grantlari va modul-rolini oladi."""
        user = _make_user("+998900060001", "content_mod")
        codes = services.get_effective_permissions(user.id)
        self.assertIn("MODERATION:VIEW", codes)
        self.assertIn("MODERATION:EDIT", codes)
        self.assertNotIn("USERS:VIEW", codes)
        self.assertTrue(
            UserRole.objects.filter(
                user=user, role=_module_role("MODERATION")
            ).exists()
        )

    def test_role_change_swaps_grants_and_roles(self):
        """Tur o'zgarganda eski grant/modul-rollar o'chadi, yangisi yoziladi."""
        user = _make_user("+998900060002", "staff")
        services.set_user_roles(user, [_module_role("TICKETS").id])
        self.assertIn("TICKETS:VIEW", services.get_effective_permissions(user.id))

        user.role = "content_mod"
        user.save()

        codes = services.get_effective_permissions(user.id)
        self.assertIn("MODERATION:VIEW", codes)
        self.assertNotIn("TICKETS:VIEW", codes)
        self.assertFalse(
            UserRole.objects.filter(user=user, role=_module_role("TICKETS")).exists()
        )
        self.assertTrue(
            UserRole.objects.filter(
                user=user, role=_module_role("MODERATION")
            ).exists()
        )

    def test_role_change_to_type_without_defaults_clears_grants(self):
        """Defaulti yo'q turga o'tganda eski grantlar tozalanadi, yangi berilmaydi."""
        user = _make_user("+998900060003", "content_mod")
        self.assertIn("MODERATION:VIEW", services.get_effective_permissions(user.id))

        user.role = "staff"
        user.save()

        self.assertEqual(services.get_effective_permissions(user.id), set())
        self.assertEqual(UserPermission.objects.filter(user=user).count(), 0)
        self.assertEqual(UserRole.objects.filter(user=user).count(), 0)

    def test_empty_type_defaults_falls_back_to_dict(self):
        """M2M bo'sh bo'lsa ROLE_DEFAULT_GRANTS fallback ishlaydi (admin)."""
        from apps.users.models import EmployeeAccountType

        admin_type = EmployeeAccountType.objects.get(code="admin")
        admin_type.default_permissions.clear()
        admin = _make_user("+998900060004", "admin")
        codes = services.get_effective_permissions(admin.id)
        self.assertIn("USERS:VIEW", codes)
        self.assertNotIn("INTEGRATIONS:VIEW", codes)

    def test_non_employee_role_change_untouched(self):
        """tenant→homeowner kabi o'zgarishlar RBAC'ga tegmaydi."""
        user = _make_user("+998900060005", "tenant")
        user.role = "homeowner"
        user.save()
        self.assertEqual(UserPermission.objects.filter(user=user).count(), 0)
