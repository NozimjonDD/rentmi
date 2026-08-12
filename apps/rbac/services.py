"""Effective permission hisoblash va Redis kesh qatlami.

Kesh siyosati (core-service AuthContextResolver/TenantAwareCacheManager porti):
- `rbac:catalog_version` — katalog (Role/ActionCatalog/Permission) o'zgarganda
  inkrement bo'ladi; foydalanuvchi kalitiga qo'shiladi, shu orqali katalog
  o'zgarishi BARCHA foydalanuvchi keshlarini bir zumda eskirtiradi.
- `rbac:user:{id}:v{version}` — foydalanuvchining effective permission
  to'plami ("MODUL:AMAL" satrlari), TTL bilan.
- Grant o'zgarganda (UserPermission signal) foydalanuvchi kaliti o'chiriladi.

Permission'lar JWT'ga yozilmaydi — har request shu keshdan tekshiriladi.
"""
import logging

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

CACHE_TTL = getattr(settings, "RBAC_CACHE_TTL", 300)
CATALOG_VERSION_KEY = "rbac:catalog_version"
USER_KEY_TEMPLATE = "rbac:user:{user_id}:v{version}"

SUPERADMIN_ROLE = "superadmin"


# Katalog versiyasi juda kam o'zgaradi — har guard tekshiruvida Redis'dan
# qayta o'qimaslik uchun qisqa muddatga process ichida ushlab turamiz.
# Narxi: boshqa processdagi katalog o'zgarishi eng ko'pi bilan shu TTL'gacha
# kechikib ko'rinadi (grant o'zgarishiga ta'sir qilmaydi — u user-kalitni
# to'g'ridan-to'g'ri o'chiradi).
_VERSION_LOCAL_TTL = 10  # soniya
_version_local = {"value": None, "expires_at": 0.0}


def _catalog_version() -> int:
    import time

    now = time.monotonic()
    if _version_local["value"] is not None and now < _version_local["expires_at"]:
        return _version_local["value"]

    version = cache.get(CATALOG_VERSION_KEY)
    if version is None:
        version = 1
        cache.set(CATALOG_VERSION_KEY, version, None)
    _version_local["value"] = version
    _version_local["expires_at"] = now + _VERSION_LOCAL_TTL
    return version


def bump_catalog_version() -> None:
    """Katalog o'zgardi — barcha foydalanuvchi keshlari eskirsin."""
    try:
        cache.incr(CATALOG_VERSION_KEY)
    except ValueError:
        cache.set(CATALOG_VERSION_KEY, 2, None)
    # Shu processda darhol ko'rinsin.
    _version_local["value"] = None
    _version_local["expires_at"] = 0.0


def _user_key(user_id: int) -> str:
    return USER_KEY_TEMPLATE.format(user_id=user_id, version=_catalog_version())


def get_effective_permissions(user_id: int) -> set:
    """Foydalanuvchining faol permission kodlari to'plami ("USERS:VIEW", ...)."""
    key = _user_key(user_id)
    cached = cache.get(key)
    if cached is not None:
        return set(cached)

    from apps.rbac.models import RbacStatus, UserPermission

    rows = UserPermission.objects.filter(
        user_id=user_id,
        status=RbacStatus.ACTIVE,
        is_deleted=False,
        permission__status=RbacStatus.ACTIVE,
        permission__is_deleted=False,
        permission__role__status=RbacStatus.ACTIVE,
        permission__role__is_deleted=False,
        permission__action__status=RbacStatus.ACTIVE,
        permission__action__is_deleted=False,
    ).values_list("permission__role__short_code", "permission__action__code")

    permissions = {f"{module}:{action}" for module, action in rows}
    cache.set(key, list(permissions), CACHE_TTL)
    return permissions


def invalidate_user_permissions(user_id: int) -> None:
    cache.delete(_user_key(user_id))


def is_superadmin(user) -> bool:
    return getattr(user, "role", None) == SUPERADMIN_ROLE or getattr(
        user, "is_superuser", False
    )


def employee_role_codes() -> frozenset:
    """Barcha xodim hisob turi kodlari: statik STAFF_ROLES + DB'dagi faol
    EmployeeAccountType kodlari. Yangi hisob turi CRUD orqali qo'shilganda
    login/guard tekshiruvlari sinmasligi uchun 60 soniya kesh bilan."""
    from apps.rbac.defaults import STAFF_ROLES

    codes = cache.get("rbac:employee_role_codes")
    if codes is None:
        from apps.users.models import EmployeeAccountType

        try:
            db_codes = set(
                EmployeeAccountType.objects.filter(
                    is_active=True, is_deleted=False
                ).values_list("code", flat=True)
            )
        except Exception:
            db_codes = set()
        codes = frozenset(set(STAFF_ROLES) | db_codes)
        cache.set("rbac:employee_role_codes", codes, 60)
    return codes


def has_permission(user, module: str, action: str) -> bool:
    """Guard'ning yadro tekshiruvi. Superadmin hamma tekshiruvdan o'tadi
    (core-service PermissionGuard semantikasi)."""
    if not getattr(user, "is_authenticated", False):
        return False
    if is_superadmin(user):
        return True
    return f"{module}:{action}" in get_effective_permissions(user.id)


def has_module_access(user, module: str) -> bool:
    """Modul bo'yicha kamida bitta faol permission bormi
    (core-service `hasRole` analogi) — UI menyu ko'rinishi uchun."""
    if not getattr(user, "is_authenticated", False):
        return False
    if is_superadmin(user):
        return True
    prefix = f"{module}:"
    return any(p.startswith(prefix) for p in get_effective_permissions(user.id))


def get_user_role_ids(user) -> set:
    """Foydalanuvchiga biriktirilgan modul-rol id'lari."""
    from apps.rbac.models import RbacStatus, UserRole

    return set(
        UserRole.objects.filter(
            user=user, is_deleted=False, status=RbacStatus.ACTIVE
        ).values_list("role_id", flat=True)
    )


def set_user_roles(user, role_ids, granted_by=None) -> dict:
    """Foydalanuvchining modul-rollar to'plamini o'rnatish (diff asosida).

    - Yangi biriktirilgan rol: modulning BARCHA faol permission'lari shablon
      sifatida UserPermission'ga yoziladi (keyin individual tahrirlanadi).
    - Uzilgan rol: UserRole yozuvi va foydalanuvchining o'sha moduldagi
      barcha permission'lari o'chiriladi (individual tahrirlar ham).
    - Saqlangan rollarning individual permission'lariga TEGILMAYDI.
    """
    from django.db import transaction

    from apps.rbac.models import Permission, RbacStatus, UserPermission, UserRole

    new_ids = set(role_ids)
    old_ids = get_user_role_ids(user)
    added, removed = new_ids - old_ids, old_ids - new_ids

    with transaction.atomic():
        if removed:
            UserRole.objects.filter(user=user, role_id__in=removed).delete()
            UserPermission.objects.filter(
                user=user, permission__role_id__in=removed
            ).delete()

        for role_id in added:
            UserRole.objects.update_or_create(
                user=user,
                role_id=role_id,
                defaults={
                    "status": RbacStatus.ACTIVE,
                    "is_deleted": False,
                    "granted_by": granted_by,
                },
            )
            for permission in Permission.objects.filter(
                role_id=role_id, is_deleted=False, status=RbacStatus.ACTIVE
            ):
                UserPermission.objects.update_or_create(
                    user=user,
                    permission=permission,
                    defaults={
                        "status": RbacStatus.ACTIVE,
                        "is_deleted": False,
                        "granted_by": granted_by,
                    },
                )

    invalidate_user_permissions(user.id)
    return {"added": sorted(added), "removed": sorted(removed)}


def account_type_default_permission_ids(role_code) -> list | None:
    """Hisob turiga admin orqali biriktirilgan default grantlar.

    None — tur topilmadi yoki unga default belgilanmagan (bunda
    ROLE_DEFAULT_GRANTS fallback ishlaydi)."""
    if not role_code:
        return None

    from apps.rbac.models import RbacStatus
    from apps.users.models import EmployeeAccountType

    account_type = EmployeeAccountType.objects.filter(
        code=role_code, is_deleted=False
    ).first()
    if account_type is None:
        return None

    ids = list(
        account_type.default_permissions.filter(
            is_deleted=False,
            status=RbacStatus.ACTIVE,
            role__is_deleted=False,
            role__status=RbacStatus.ACTIVE,
            action__is_deleted=False,
            action__status=RbacStatus.ACTIVE,
        ).values_list("id", flat=True)
    )
    return ids or None


def apply_role_defaults(user, granted_by=None, replace=False) -> int:
    """User.role'ga mos default grantlarni qo'llash.

    Default to'plam avval EmployeeAccountType.default_permissions'dan olinadi
    (Django admin'da tur uchun belgilangan), bo'sh bo'lsa ROLE_DEFAULT_GRANTS
    fallback. Grantlar bilan birga tegishli modul-rollar (UserRole) ham
    biriktiriladi. Yangi xodim yaratilganda (signal) va xodim turi
    o'zgartirilganda (replace=True — eski grant va modul-rollar o'chirilib,
    yangi tur to'plami yoziladi) chaqiriladi. Qaytaradi: yozilgan grant soni.
    """
    from django.db import transaction

    from apps.rbac.defaults import ROLE_DEFAULT_GRANTS
    from apps.rbac.models import Permission, RbacStatus, UserPermission, UserRole

    permission_ids = account_type_default_permission_ids(getattr(user, "role", None))
    if permission_ids is None:
        grants = ROLE_DEFAULT_GRANTS.get(getattr(user, "role", None))
        if grants is None:
            permission_ids = []
        else:
            wanted = {
                (module, action)
                for module, actions in grants.items()
                for action in actions
            }
            permissions = Permission.objects.filter(
                is_deleted=False,
                role__short_code__in={m for m, _ in wanted},
            ).select_related("role", "action")
            permission_ids = [
                p.id
                for p in permissions
                if (p.role.short_code, p.action.code) in wanted
            ]

    if not permission_ids and not replace:
        return 0

    module_ids = set(
        Permission.objects.filter(id__in=permission_ids).values_list(
            "role_id", flat=True
        )
    )

    created = 0
    with transaction.atomic():
        if replace:
            UserPermission.objects.filter(user=user).delete()
            UserRole.objects.filter(user=user).delete()

        for pid in permission_ids:
            _, was_created = UserPermission.objects.update_or_create(
                user=user,
                permission_id=pid,
                defaults={"status": RbacStatus.ACTIVE, "is_deleted": False},
            )
            if was_created:
                created += 1
        for role_id in module_ids:
            UserRole.objects.update_or_create(
                user=user,
                role_id=role_id,
                defaults={
                    "status": RbacStatus.ACTIVE,
                    "is_deleted": False,
                    "granted_by": granted_by,
                },
            )
        if granted_by is not None:
            UserPermission.objects.filter(user=user, granted_by__isnull=True).update(
                granted_by=granted_by
            )

    invalidate_user_permissions(user.id)
    return created
