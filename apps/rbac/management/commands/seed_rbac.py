"""RBAC katalogini sinxronlash va xodimlarga default grantlarni to'ldirish.

Idempotent: yangi modul/amal/juftlik qo'shadi, mavjudini o'chirmaydi.
Xodimlarga faqat YETISHMAYOTGAN default grantlar qo'shiladi — qo'lda
berilgan/olib tashlangan individual grantlarga tegilmaydi (--replace
bayrog'i bundan mustasno).
"""
from django.core.management.base import BaseCommand

from apps.rbac import services
from apps.rbac.defaults import (
    ACCOUNT_TYPE_DEFAULTS,
    ACTIONS,
    MODULE_ACTIONS,
    MODULES,
    ROLE_DEFAULT_GRANTS,
)
from apps.rbac.models import ActionCatalog, Permission, Role


class Command(BaseCommand):
    help = "RBAC katalogi va default grantlarni seed qilish (idempotent)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--replace",
            action="store_true",
            help="Xodim grantlarini rol default'iga TO'LIQ almashtirish (ehtiyot bo'ling)",
        )

    def handle(self, *args, **options):
        # Django update_or_create o'zgarish bo'lmasa ham save/post_save otadi —
        # har save katalog versiyasini bump qilib barcha foydalanuvchi
        # keshlarini bekor qilardi. Seed davomida katalog signalini uzamiz;
        # oxirida bitta yakuniy bump yetarli.
        from django.db.models.signals import post_delete, post_save

        from apps.rbac.signals import _invalidate_on_catalog_change

        for signal in (post_save, post_delete):
            for sender in (Role, ActionCatalog, Permission):
                signal.disconnect(_invalidate_on_catalog_change, sender=sender)
        try:
            self._seed(*args, **options)
        finally:
            for signal in (post_save, post_delete):
                for sender in (Role, ActionCatalog, Permission):
                    signal.connect(_invalidate_on_catalog_change, sender=sender)

    def _seed(self, *args, **options):
        created_roles = 0
        for short_code, name, sort_order in MODULES:
            _, created = Role.objects.update_or_create(
                short_code=short_code,
                defaults={"name": name, "sort_order": sort_order, "is_deleted": False},
            )
            created_roles += created

        created_actions = 0
        for code, name in ACTIONS:
            _, created = ActionCatalog.objects.update_or_create(
                code=code, defaults={"name": name, "is_deleted": False}
            )
            created_actions += created

        roles = {r.short_code: r for r in Role.objects.filter(is_deleted=False)}
        actions = {a.code: a for a in ActionCatalog.objects.filter(is_deleted=False)}

        created_permissions = 0
        for module, action_codes in MODULE_ACTIONS.items():
            for action_code in action_codes:
                _, created = Permission.objects.update_or_create(
                    role=roles[module],
                    action=actions[action_code],
                    defaults={"is_deleted": False},
                )
                created_permissions += created

        # Hisob turlari (TZ 4.1.3.2) va ularning default grantlari.
        # Tur mavjud bo'lsa yozuvga tegilmaydi; default to'plam faqat BO'SH
        # bo'lganda yoziladi — admin tahrirlarini deploy overwrite qilmaydi.
        from apps.users.models import EmployeeAccountType

        created_types = 0
        seeded_defaults = 0
        for code, label, description, order, protected, grants in ACCOUNT_TYPE_DEFAULTS:
            account_type, created = EmployeeAccountType.objects.get_or_create(
                code=code,
                defaults={
                    "label": label,
                    "description": description,
                    "sort_order": order,
                    "is_protected": protected,
                },
            )
            created_types += created
            if grants and not account_type.is_deleted and not account_type.default_permissions.exists():
                wanted = {
                    (module, action)
                    for module, action_codes in grants.items()
                    for action in action_codes
                }
                permissions = [
                    p
                    for p in Permission.objects.filter(
                        is_deleted=False,
                        role__short_code__in={m for m, _ in wanted},
                    ).select_related("role", "action")
                    if (p.role.short_code, p.action.code) in wanted
                ]
                account_type.default_permissions.set(permissions)
                seeded_defaults += len(permissions)

        from django.contrib.auth import get_user_model

        User = get_user_model()
        staff_users = User.objects.filter(
            role__in=ROLE_DEFAULT_GRANTS.keys(), is_deleted=False
        )
        granted = 0
        for user in staff_users:
            granted += services.apply_role_defaults(user, replace=options["replace"])

        services.bump_catalog_version()
        self.stdout.write(
            self.style.SUCCESS(
                f"RBAC seed: +{created_roles} modul, +{created_actions} amal, "
                f"+{created_permissions} permission, +{created_types} hisob turi "
                f"(+{seeded_defaults} default grant), {staff_users.count()} xodimga "
                f"+{granted} grant"
            )
        )
