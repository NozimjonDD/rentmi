"""RBAC DRF guard (permissions.module_permission) unit testlari.

Bu yerda guard klassining HTTP metod -> amal mapping'i va action override
tekshiriladi (has_permission darajasida, RequestFactory bilan).
"""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings

from apps.rbac.models import Permission, RbacStatus, UserPermission
from apps.rbac.permissions import IsStaffRole, IsSuperadmin, module_permission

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

_LOCMEM = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "rbac-perm-tests",
    }
}


def _make_user(phone_number, role="staff"):
    user = User(phone_number=phone_number, role=role)
    user.set_password("testpass123")
    user.save()
    return user


def _grant(user, module, action):
    """Foydalanuvchiga bitta individual permission beradi."""
    permission = Permission.objects.get(
        role__short_code=module, action__code=action, is_deleted=False
    )
    UserPermission.objects.create(
        user=user, permission=permission, status=RbacStatus.ACTIVE
    )


@override_settings(CACHES=_LOCMEM)
class ModulePermissionMappingTests(_NoActivityLogMixin, TestCase):
    """HTTP metod -> amal mapping'i (GET->VIEW, POST->CREATE, ...)."""

    def setUp(self):
        super().setUp()
        cache.clear()
        call_command("seed_rbac")
        self.factory = RequestFactory()
        # staff xodim: USERS'da faqat VIEW, MODERATION'da to'liq to'plam beriladi.
        self.staff = _make_user("+998900050001", "staff")
        _grant(self.staff, "USERS", "VIEW")
        for action in ("VIEW", "CREATE", "EDIT", "DELETE"):
            _grant(self.staff, "MODERATION", action)

    def _check(self, method, module, action=None):
        perm_class = module_permission(module, action=action)
        request = getattr(self.factory, method.lower())("/")
        request.user = self.staff
        return perm_class().has_permission(request, view=object())

    def test_get_maps_to_view(self):
        # staff USERS:VIEW ga ega.
        self.assertTrue(self._check("GET", "USERS"))

    def test_post_maps_to_create(self):
        # staff USERS:CREATE ga ega EMAS.
        self.assertFalse(self._check("POST", "USERS"))

    def test_put_maps_to_edit(self):
        self.assertFalse(self._check("PUT", "USERS"))

    def test_patch_maps_to_edit(self):
        self.assertFalse(self._check("PATCH", "USERS"))

    def test_delete_maps_to_delete(self):
        self.assertFalse(self._check("DELETE", "USERS"))

    def test_moderation_full_access(self):
        # staff MODERATION to'liq (VIEW/CREATE/EDIT/DELETE) grantga ega.
        self.assertTrue(self._check("GET", "MODERATION"))
        self.assertTrue(self._check("POST", "MODERATION"))
        self.assertTrue(self._check("PUT", "MODERATION"))
        self.assertTrue(self._check("DELETE", "MODERATION"))

    def test_action_override(self):
        """action= bilan aniq amal metoddan qat'i nazar ishlatiladi.

        POST so'rov, lekin action='VIEW' berilgan -> VIEW tekshiriladi.
        staff USERS:VIEW ga ega, shuning uchun ruxsat beriladi.
        """
        self.assertTrue(self._check("POST", "USERS", action="VIEW"))
        # action='DELETE' bilan esa staff USERS:DELETE'ga ega emas.
        self.assertFalse(self._check("GET", "USERS", action="DELETE"))

    def test_class_is_cached(self):
        """Bir xil (modul, amal) juftligi uchun bitta klass qaytadi."""
        self.assertIs(
            module_permission("USERS", action="VIEW"),
            module_permission("USERS", action="VIEW"),
        )


@override_settings(CACHES=_LOCMEM)
class RoleGuardTests(_NoActivityLogMixin, TestCase):
    """IsStaffRole va IsSuperadmin guardlari."""

    def setUp(self):
        super().setUp()
        cache.clear()
        self.factory = RequestFactory()

    def _check(self, guard, user):
        request = self.factory.get("/")
        request.user = user
        return guard().has_permission(request, view=object())

    def test_staff_role_allows_staff(self):
        staff = _make_user("+998900060001", "staff")
        self.assertTrue(self._check(IsStaffRole, staff))

    def test_staff_role_allows_admin(self):
        admin = _make_user("+998900060005", "admin")
        self.assertTrue(self._check(IsStaffRole, admin))

    def test_staff_role_denies_tenant(self):
        tenant = _make_user("+998900060002", "tenant")
        self.assertFalse(self._check(IsStaffRole, tenant))

    def test_superadmin_guard_allows_superadmin(self):
        sa = _make_user("+998900060003", "superadmin")
        self.assertTrue(self._check(IsSuperadmin, sa))

    def test_superadmin_guard_denies_admin(self):
        admin = _make_user("+998900060004", "admin")
        self.assertFalse(self._check(IsSuperadmin, admin))
