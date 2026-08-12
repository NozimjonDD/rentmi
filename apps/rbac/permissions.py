"""DRF guard — core-service PermissionGuard'ning Django porti.

Ishlatilishi (FAQAT admin panel view'larida, mobile'ga qo'yilmaydi):

    from apps.rbac.permissions import module_permission

    class AdminUserListAPIView(generics.ListAPIView):
        permission_classes = [module_permission("USERS")]

HTTP metod -> amal mapping'i default: GET/HEAD/OPTIONS -> VIEW,
POST -> CREATE, PUT/PATCH -> EDIT, DELETE -> DELETE. Action-endpointlar
(masalan POST .../block/) uchun `action=` bilan aniq amal beriladi:

    permission_classes = [module_permission("MODERATION", action="EDIT")]
"""
from rest_framework.permissions import BasePermission

from apps.rbac import services

METHOD_ACTION_MAP = {
    "GET": "VIEW",
    "HEAD": "VIEW",
    "OPTIONS": "VIEW",
    "POST": "CREATE",
    "PUT": "EDIT",
    "PATCH": "EDIT",
    "DELETE": "DELETE",
}

_class_cache = {}


def module_permission(module: str, action: str = None):
    """Berilgan modul uchun DRF permission klassi qaytaradi (klass keshlanadi)."""
    cache_key = (module, action)
    if cache_key in _class_cache:
        return _class_cache[cache_key]

    class _ModulePermission(BasePermission):
        message = f"Sizda bu amal uchun ruxsat yo'q ({module})."

        def has_permission(self, request, view):
            required = action or METHOD_ACTION_MAP.get(request.method, "VIEW")
            return services.has_permission(request.user, module, required)

    _ModulePermission.__name__ = f"Rbac{module.title()}{(action or 'ByMethod').title()}Permission"
    _class_cache[cache_key] = _ModulePermission
    return _ModulePermission


class IsStaffRole(BasePermission):
    """Har qanday xodim roli — modul talab qilinmaydigan endpointlar uchun
    (o'z profili, UI xato-log intake va h.k.)."""

    message = "Faqat xodimlar uchun."

    def has_permission(self, request, view):
        return (
            getattr(request.user, "is_authenticated", False)
            and getattr(request.user, "role", None) in services.employee_role_codes()
        )


class IsSuperadmin(BasePermission):
    """Faqat superadmin (RBAC boshqaruvi, integratsiya sozlamalari)."""

    message = "Faqat superadmin uchun."

    def has_permission(self, request, view):
        return getattr(request.user, "is_authenticated", False) and services.is_superadmin(
            request.user
        )
