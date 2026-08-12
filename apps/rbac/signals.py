"""Kesh invalidatsiyasi (core-service EffectivePermissionInvalidator porti)
va yangi xodimga default grantlar."""
from django.conf import settings
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from apps.rbac import services
from apps.rbac.models import ActionCatalog, Permission, Role, UserPermission


@receiver(post_save, sender=UserPermission)
@receiver(post_delete, sender=UserPermission)
def _invalidate_on_grant_change(sender, instance, **kwargs):
    services.invalidate_user_permissions(instance.user_id)


@receiver(post_save, sender=Role)
@receiver(post_delete, sender=Role)
@receiver(post_save, sender=ActionCatalog)
@receiver(post_delete, sender=ActionCatalog)
@receiver(post_save, sender=Permission)
@receiver(post_delete, sender=Permission)
def _invalidate_on_catalog_change(sender, instance, **kwargs):
    services.bump_catalog_version()


@receiver(pre_save, sender=settings.AUTH_USER_MODEL)
def _capture_old_role(sender, instance, update_fields=None, **kwargs):
    """Rol o'zgarishini post_save'da aniqlash uchun eski qiymatni ushlab qolish.

    update_fields berilgan-u ichida "role" bo'lmasa (masalan last_login save)
    DB'ga qo'shimcha so'rov yubormaymiz."""
    instance._rbac_old_role = None
    if instance.pk is None:
        return
    if update_fields is not None and "role" not in update_fields:
        return
    instance._rbac_old_role = (
        sender.objects.filter(pk=instance.pk).values_list("role", flat=True).first()
    )


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def _grant_defaults_to_new_staff(sender, instance, created, **kwargs):
    """Yangi xodimga yoki hisob turi o'zgargan xodimga default grantlar.

    Yaratilganda — turiga mos defaultlar qo'shiladi. Tur O'ZGARGANDA —
    eski grant/modul-rollar o'chirilib, yangi tur defaultlari yoziladi
    (replace=True). Xodim bo'lmagan rollar (tenant/homeowner...) orasidagi
    o'zgarishlarga tegilmaydi."""
    employee_codes = services.employee_role_codes()
    if created:
        if instance.role in employee_codes:
            services.apply_role_defaults(instance)
        return

    old_role = getattr(instance, "_rbac_old_role", None)
    if not old_role or old_role == instance.role:
        return
    if old_role in employee_codes or instance.role in employee_codes:
        services.apply_role_defaults(instance, replace=True)
