"""RBAC modellari — universal-crm core-service sxemasining Django porti.

Jadval mosligi (core-service -> rentmi):
    role                  -> rbac_role          (modul katalogi, short_code unique)
    action_catalog        -> rbac_action_catalog (umumiy amallar: VIEW/CREATE/...)
    permission            -> rbac_permission     (modul x amal juftligi)
    assignment_permission -> rbac_user_permission (rentmi'da Assignment yo'q —
                             grant to'g'ridan-to'g'ri User'ga biriktiriladi)

Permission'lar JWT tokenga KIRITILMAYDI — har request'da Redis keshidan
tekshiriladi (apps.rbac.services). Guard faqat admin panel API'lariga
qo'yiladi, mobile API'larga qo'yilmaydi.
"""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from project_backend.models import BaseModel


class RbacStatus(models.TextChoices):
    ACTIVE = "active", _("Active")
    INACTIVE = "inactive", _("Inactive")


class Role(BaseModel):
    """Modul katalogi (core-service `role` jadvali).

    Rentmi kontekstida bu foydalanuvchi roli EMAS — admin paneldagi modul
    (USERS, MODERATION, BILLING...). Foydalanuvchi roli User.role'da qoladi
    va faqat default grant to'plamini tanlashda ishlatiladi.
    """

    short_code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=255)
    status = models.CharField(
        max_length=16, choices=RbacStatus.choices, default=RbacStatus.ACTIVE
    )
    parent_role = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="children"
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "rbac_role"
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.short_code


class ActionCatalog(BaseModel):
    """Umumiy amallar katalogi (core-service `action_catalog`)."""

    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=255)
    description = models.CharField(max_length=500, blank=True, default="")
    status = models.CharField(
        max_length=16, choices=RbacStatus.choices, default=RbacStatus.ACTIVE
    )

    class Meta:
        db_table = "rbac_action_catalog"
        ordering = ["id"]

    def __str__(self):
        return self.code


class Permission(BaseModel):
    """Modul x amal juftligi (core-service `permission`)."""

    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="permissions")
    action = models.ForeignKey(
        ActionCatalog, on_delete=models.CASCADE, related_name="permissions"
    )
    status = models.CharField(
        max_length=16, choices=RbacStatus.choices, default=RbacStatus.ACTIVE
    )

    class Meta:
        db_table = "rbac_permission"
        constraints = [
            models.UniqueConstraint(
                fields=["role", "action"], name="uk_rbac_permission_role_action"
            )
        ]

    @property
    def code(self) -> str:
        return f"{self.role.short_code}:{self.action.code}"

    def __str__(self):
        return self.code


class UserRole(BaseModel):
    """Foydalanuvchiga biriktirilgan modul-rol.

    Rol — shablon: biriktirilganda modulning barcha permission'lari
    UserPermission'ga yoziladi, keyin ular individual tahrirlanadi.
    Guard tekshiruvi FAQAT UserPermission'ga qaraydi — bu jadval UI'da
    "qaysi modullar biriktirilgan"ni ko'rsatish va shablonni qo'llash uchun.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="rbac_roles"
    )
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_roles")
    status = models.CharField(
        max_length=16, choices=RbacStatus.choices, default=RbacStatus.ACTIVE
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rbac_roles_given",
    )

    class Meta:
        db_table = "rbac_user_role"
        constraints = [
            models.UniqueConstraint(fields=["user", "role"], name="uk_rbac_user_role")
        ]

    def __str__(self):
        return f"user={self.user_id} role={self.role_id} ({self.status})"


class UserPermission(BaseModel):
    """Permission'ni foydalanuvchiga individual biriktirish
    (core-service `assignment_permission` analogi)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="rbac_permissions"
    )
    permission = models.ForeignKey(
        Permission, on_delete=models.CASCADE, related_name="user_grants"
    )
    status = models.CharField(
        max_length=16, choices=RbacStatus.choices, default=RbacStatus.ACTIVE
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rbac_grants_given",
    )

    class Meta:
        db_table = "rbac_user_permission"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "permission"], name="uk_rbac_user_permission"
            )
        ]

    def __str__(self):
        return f"user={self.user_id} perm={self.permission_id} ({self.status})"
