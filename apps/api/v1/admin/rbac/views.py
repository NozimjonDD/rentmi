"""RBAC boshqaruv API — permission katalogi va individual grantlar.

Permission'lar tokenga kiritilmaydi: UI login'dan keyin GET rbac/me/ bilan
effective to'plamni oladi; backend har request'da Redis keshidan tekshiradi.
"""
from django.contrib.auth import get_user_model
from django.db import models, transaction
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.confirmation import require_confirmation
from apps.common.logging_utils import log_activity
from apps.rbac import services
from apps.rbac.defaults import ROLE_DEFAULT_GRANTS, STAFF_ROLES
from apps.rbac import services as rbac_services
from apps.rbac.models import Permission, RbacStatus, Role, UserPermission
from apps.rbac.permissions import IsStaffRole, IsSuperadmin, module_permission

from . import serializers

User = get_user_model()


class ModuleListAPIView(generics.ListAPIView):
    """Barcha modullar va ularning permission'lari (UI matritsa uchun)."""

    serializer_class = serializers.ModuleSerializer
    permission_classes = [module_permission("RBAC", action="VIEW")]
    pagination_class = None
    queryset = (
        Role.objects.filter(is_deleted=False)
        .prefetch_related(
            # O'chirilganlar DB darajasida chiqarib tashlanadi — serializer'da
            # Python filtratsiyasiga hojat qolmaydi.
            models.Prefetch(
                "permissions",
                queryset=Permission.objects.filter(is_deleted=False).select_related("action"),
            )
        )
        .order_by("sort_order", "id")
    )


class MyPermissionsAPIView(APIView):
    """Joriy xodimning effective permission'lari — admin-ui middleware manbasi."""

    permission_classes = [IsStaffRole]

    def get(self, request):
        if services.is_superadmin(request.user):
            permissions = sorted(
                p.code
                for p in Permission.objects.filter(
                    is_deleted=False, status=RbacStatus.ACTIVE
                ).select_related("role", "action")
            )
            return Response(
                {"role": request.user.role, "is_superadmin": True, "permissions": permissions}
            )
        return Response(
            {
                "role": request.user.role,
                "is_superadmin": False,
                "permissions": sorted(services.get_effective_permissions(request.user.id)),
            }
        )


class RoleDefaultsAPIView(APIView):
    """Rol -> default grant shablonlari (UI'da 'defaultga qaytarish' uchun)."""

    permission_classes = [module_permission("RBAC", action="VIEW")]

    def get(self, request):
        return Response(ROLE_DEFAULT_GRANTS)


class UserPermissionsAPIView(APIView):
    """Xodimning individual grantlarini ko'rish (RBAC:VIEW) va
    to'liq almashtirish (faqat superadmin)."""

    def get_permissions(self):
        if self.request.method == "PUT":
            return [IsSuperadmin()]
        return [module_permission("RBAC", action="VIEW")()]

    def _get_staff_user(self, pk):
        return generics.get_object_or_404(
            User.objects.filter(is_deleted=False, role__in=rbac_services.employee_role_codes()), pk=pk
        )

    def get(self, request, pk):
        user = self._get_staff_user(pk)
        grants = UserPermission.objects.filter(
            user=user, is_deleted=False, status=RbacStatus.ACTIVE
        ).select_related("permission__role", "permission__action")
        return Response(
            {
                "user_id": user.id,
                "role": user.role,
                "grants": serializers.UserPermissionListSerializer(grants, many=True).data,
            }
        )

    def put(self, request, pk):
        user = self._get_staff_user(pk)
        serializer = serializers.UserPermissionUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_ids = set(serializer.validated_data["permission_ids"])

        # Kritik operatsiya (TZ A1/4.2.2): ruxsatlarni to'liq almashtirish
        # qo'shimcha tasdiqlash talab qiladi.
        decision = require_confirmation(
            request,
            action_key=f"rbac:user_permissions:{user.id}",
            payload={"permission_ids": sorted(new_ids)},
        )
        if decision.needs_confirmation:
            return decision.response

        old_ids = set(
            UserPermission.objects.filter(
                user=user, is_deleted=False, status=RbacStatus.ACTIVE
            ).values_list("permission_id", flat=True)
        )

        with transaction.atomic():
            UserPermission.objects.filter(user=user).exclude(
                permission_id__in=new_ids
            ).delete()
            for pid in new_ids - old_ids:
                UserPermission.objects.update_or_create(
                    user=user,
                    permission_id=pid,
                    defaults={
                        "status": RbacStatus.ACTIVE,
                        "is_deleted": False,
                        "granted_by": request.user,
                    },
                )

        services.invalidate_user_permissions(user.id)
        log_activity(
            category="rbac",
            action="user_permissions_updated",
            resource="user",
            resource_id=str(user.id),
            message=f"Xodim (id={user.id}, {user.role}) ruxsatlari yangilandi",
            details={
                "added": sorted(new_ids - old_ids),
                "removed": sorted(old_ids - new_ids),
            },
            user=request.user,
        )
        return Response({"detail": "Ruxsatlar yangilandi.", "count": len(new_ids)})


class UserRolesAPIView(APIView):
    """Xodimga biriktirilgan modul-rollar: ko'rish (RBAC:VIEW) va
    to'plamni o'rnatish (faqat superadmin).

    PUT {"role_ids": [...]} — diff asosida: yangi rol biriktirilganda
    modulning barcha permission'lari shablon sifatida beriladi; uzilganda
    o'sha modulning barcha grantlari o'chiriladi. Qolgan rollarning
    individual permission'lariga tegilmaydi.
    """

    def get_permissions(self):
        if self.request.method == "PUT":
            return [IsSuperadmin()]
        return [module_permission("RBAC", action="VIEW")()]

    def _get_staff_user(self, pk):
        return generics.get_object_or_404(
            User.objects.filter(is_deleted=False, role__in=rbac_services.employee_role_codes()), pk=pk
        )

    def get(self, request, pk):
        user = self._get_staff_user(pk)
        roles = Role.objects.filter(
            user_roles__user=user,
            user_roles__is_deleted=False,
            user_roles__status=RbacStatus.ACTIVE,
            is_deleted=False,
        ).order_by("sort_order", "id")
        return Response(
            {
                "user_id": user.id,
                "role": user.role,
                "roles": [
                    {"id": r.id, "short_code": r.short_code, "name": r.name}
                    for r in roles
                ],
            }
        )

    def put(self, request, pk):
        user = self._get_staff_user(pk)
        serializer = serializers.UserRolesUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Kritik operatsiya (TZ A1/4.2.2): modul-rollarni almashtirish
        # qo'shimcha tasdiqlash talab qiladi.
        decision = require_confirmation(
            request,
            action_key=f"rbac:user_roles:{user.id}",
            payload={"role_ids": sorted(serializer.validated_data["role_ids"])},
        )
        if decision.needs_confirmation:
            return decision.response

        diff = services.set_user_roles(
            user, serializer.validated_data["role_ids"], granted_by=request.user
        )
        log_activity(
            category="rbac",
            action="user_roles_updated",
            resource="user",
            resource_id=str(user.id),
            message=f"Xodim (id={user.id}) modul-rollari yangilandi",
            details=diff,
            user=request.user,
        )
        return Response({"detail": "Rollar yangilandi.", **diff})


class UserPermissionsResetAPIView(APIView):
    """Xodim grantlarini roliga mos defaultga qaytarish (faqat superadmin)."""

    permission_classes = [IsSuperadmin]

    def post(self, request, pk):
        user = generics.get_object_or_404(
            User.objects.filter(is_deleted=False, role__in=rbac_services.employee_role_codes()), pk=pk
        )
        if user.role in ROLE_DEFAULT_GRANTS:
            # admin — to'liq default to'plam
            count = services.apply_role_defaults(user, granted_by=request.user, replace=True)
        else:
            # staff — biriktirilgan modul-rollar shabloni qayta qo'llanadi
            # (individual tahrirlar bekor bo'ladi, rollar saqlanadi)
            role_ids = services.get_user_role_ids(user)
            services.set_user_roles(user, [], granted_by=request.user)
            diff = services.set_user_roles(user, role_ids, granted_by=request.user)
            count = len(diff["added"])
        log_activity(
            category="rbac",
            action="user_permissions_reset",
            resource="user",
            resource_id=str(user.id),
            message=f"Xodim (id={user.id}) ruxsatlari '{user.role}' defaultiga qaytarildi",
            user=request.user,
        )
        return Response(
            {"detail": "Default ruxsatlar qo'llandi.", "count": count},
            status=status.HTTP_200_OK,
        )
