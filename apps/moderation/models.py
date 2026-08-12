from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from project_backend.models import BaseModel
from apps.moderation.choices import (
    BlockReasonChoices,
    ReportReasonCategory,
    ReportStatusChoices,
)


def default_dict():
    return {
    "uz": "default_uz",
    "ru": "default_ru",
    "en": "default_en",
    "oz": "default_en",
}

class ReportReason(BaseModel):
    """
    Defines the selectable report reasons shown to mobile users.

    Each reason is tagged with which content types it applies to so the client
    can filter the list per context (announcement, user, message, review).
    """

    code = models.SlugField(
        _("code"),
        unique=True,
        max_length=64,
        help_text=_("Machine-readable identifier used by the mobile client."),
    )
    category = models.CharField(
        _("category"),
        max_length=32,
        choices=ReportReasonCategory.choices,
        db_index=True,
    )
    label = models.CharField(_("label"), max_length=200)
    label_json = models.JSONField(default=default_dict)
    description_json = models.JSONField(default=default_dict)

    # Applicability flags
    applies_to_announcement = models.BooleanField(
        _("applies to announcement"), default=False
    )
    applies_to_user = models.BooleanField(_("applies to user"), default=False)
    applies_to_message = models.BooleanField(_("applies to message"), default=False)
    applies_to_review = models.BooleanField(_("applies to review"), default=False)

    display_order = models.PositiveIntegerField(_("display order"), default=100)
    is_active = models.BooleanField(_("is active"), default=True)

    class Meta:
        db_table = "moderation_report_reason"
        ordering = ["category", "display_order", "id"]
        verbose_name = _("report reason")
        verbose_name_plural = _("report reasons")

    def __str__(self) -> str:
        return f"{self.code} ({self.category})"

class ContentReport(BaseModel):
    """
    A report submitted by a user against a piece of content.

    Uses Django's ``ContentType`` framework to reference any model generically.
    ``reported_user`` is a denormalized FK to the content owner for quick lookups.
    """

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("reporter"),
        on_delete=models.CASCADE,
        related_name="submitted_reports",
    )

    # Generic FK to the reported content object
    content_type = models.ForeignKey(
        ContentType,
        verbose_name=_("content type"),
        on_delete=models.CASCADE,
    )
    object_id = models.PositiveBigIntegerField(_("object id"))
    reported_content = GenericForeignKey("content_type", "object_id")

    # Denormalized owner of the reported content (may be null if unknown)
    reported_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("reported user"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports_against",
    )

    reason = models.ForeignKey(
        ReportReason,
        verbose_name=_("reason"),
        on_delete=models.PROTECT,
        related_name="reports",
    )
    description = models.TextField(_("description"), blank=True)

    status = models.CharField(
        _("status"),
        max_length=20,
        choices=ReportStatusChoices.choices,
        default=ReportStatusChoices.PENDING,
        db_index=True,
    )
    sla_deadline = models.DateTimeField(_("SLA deadline"), null=True, blank=True)

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("reviewed by"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_reports",
    )
    reviewed_at = models.DateTimeField(_("reviewed at"), null=True, blank=True)
    admin_notes = models.TextField(_("admin notes"), blank=True)

    reporter_ip = models.GenericIPAddressField(
        _("reporter IP"), null=True, blank=True
    )
    reporter_device_id = models.CharField(
        _("reporter device ID"), max_length=128, blank=True
    )

    class Meta:
        db_table = "moderation_content_report"
        verbose_name = _("content report")
        verbose_name_plural = _("content reports")
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["content_type", "object_id"]),
            models.Index(fields=["reporter", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"Report #{self.pk} by user {self.reporter_id} — {self.status}"

    def save(self, *args, **kwargs) -> None:
        if self.sla_deadline is None and self.created_at is None:
            # Set SLA deadline to 24 hours from now on first save.
            # created_at is populated by auto_now_add, so we use timezone.now().
            self.sla_deadline = timezone.now() + timezone.timedelta(hours=24)
        super().save(*args, **kwargs)

class UserBlock(BaseModel):
    """
    Records that ``blocker`` has blocked ``blocked_user``.

    Soft-deleted via BaseModel.is_deleted instead of hard deletion so history
    is preserved. The unique constraint is conditioned on ``is_deleted=False``
    to allow re-blocking after unblocking.
    """

    blocker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("blocker"),
        on_delete=models.CASCADE,
        related_name="blocks_made",
    )
    blocked_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("blocked user"),
        on_delete=models.CASCADE,
        related_name="blocks_received",
    )
    reason = models.CharField(
        _("reason"),
        max_length=20,
        choices=BlockReasonChoices.choices,
        default=BlockReasonChoices.OTHER,
    )
    description = models.TextField(_("description"), blank=True)
    is_admin_block = models.BooleanField(
        _("admin block"),
        default=False,
        db_index=True,
        help_text=_("True if created by an admin blocking the account, not a user-to-user block."),
    )

    class Meta:
        db_table = "moderation_user_block"
        verbose_name = _("user block")
        verbose_name_plural = _("user blocks")
        constraints = [
            models.UniqueConstraint(
                fields=["blocker", "blocked_user"],
                condition=Q(is_deleted=False),
                name="unique_active_block",
            ),
            models.CheckConstraint(
                condition=~Q(blocker=F("blocked_user")),
                name="cannot_block_self",
            ),
        ]
        indexes = [
            models.Index(fields=["blocker", "is_deleted"]),
            models.Index(fields=["blocked_user", "is_deleted"]),
        ]

    def __str__(self) -> str:
        return f"UserBlock #{self.pk}: {self.blocker_id} → {self.blocked_user_id}"
