import logging

from django.db import models
from django.utils.translation import gettext_lazy as _
from django.utils import timezone
from django.db import transaction

from ..users.models import User

logger = logging.getLogger(__name__)

from firebase_admin import messaging

from apps.common.models import BaseModel
from apps.common.utils import SUPPORTED_LANGS
from apps.users import models as user_models
from apps.common.choices import NotificationTypeChoices, NotificationDetailedEventTypes
from . import utils as notification_utils


class NotificationType(BaseModel):
    class Meta:
        db_table = "notification_type"
        verbose_name = _("Notification Type")
        verbose_name_plural = _("Notification Types")

    name = models.CharField(_("Name"), max_length=255, null=True, blank=True)
    type = models.CharField(_("Type"), max_length=255, choices=NotificationTypeChoices.choices, unique=True)
    icon = models.ImageField(verbose_name=_("Icon"), upload_to="notification_type/icons/", null=True, blank=True)
    image = models.ImageField(verbose_name=_("Image"), upload_to="notification_type/images/", null=True, blank=True)

    def __str__(self):
        return self.get_type_display()


class NotificationTemplate(BaseModel):
    class Meta:
        db_table = "notification_template"
        verbose_name = _("Notification template")
        verbose_name_plural = _("Notification templates")

    type = models.CharField(
        verbose_name=_("Template type"), max_length=100, choices=NotificationDetailedEventTypes.choices
    )
    title = models.CharField(verbose_name=_("Title"), max_length=255)
    body = models.TextField(verbose_name=_("body"))
    route = models.CharField(verbose_name=_("mobile route"), max_length=200, null=True, blank=True)
    button_name = models.CharField(verbose_name=_("route button name"), null=True, blank=True)

    def __str__(self):
        return self.get_type_display()


DETAILED_TO_MOBILE_CATEGORY = {
    "NEW_REQUEST": "new_request",
    "REQUEST_UNREVIEWED": "new_request",

    "REQUEST_PENDING": "request_status",
    "REQUEST_ACCEPTED": "request_status",
    "REQUEST_REJECTED": "request_status",
    "REQUEST_DISCUSSION": "request_status",
    "TENANT_FEEDBACK": "request_status",
    "READY_TO_CONTRACT": "request_status",
    "NEW_CONTRACT": "request_status",
    "ACCEPTED_CONTRACT": "request_status",
    "REJECTED_CONTRACT": "request_status",

    "UPDATE_MODERATION_SENT": "listing_moderation",
    "UPDATE_MODERATION_APPROVED": "listing_moderation",
    "UPDATE_MODERATION_REJECTED": "listing_moderation",
    "UPDATE_MODERATION_NEEDS_CORRECTION": "listing_moderation",
    "UPDATE_MODERATION_BLOCKED": "listing_moderation",
    "UPDATE_MODERATION_UNBLOCKED": "listing_moderation",
    "ANNOUNCEMENT_WARNING": "listing_moderation",

    "SCORING_COMPLETED": "scoring_completed",
    "SCORING_FAILED": "scoring_completed",

    "FILTER_MATCH": "filter_match",
}


class Notification(BaseModel):
    class Meta:
        db_table = "notification"
        verbose_name = _("Notification")
        verbose_name_plural = _("Notifications")

    type = models.ForeignKey(to="NotificationType", verbose_name=_("Type"), on_delete=models.CASCADE, related_name="notifications")
    template = models.ForeignKey(
        to="NotificationTemplate",
        on_delete=models.SET_NULL,
        verbose_name=_("Notification template"),
        related_name="temp_notifications",
        null=True,
        blank=True,
    )
    title = models.CharField(_("Title"), max_length=255)
    description = models.TextField(_("Description"), null=True, blank=True)
    context = models.JSONField(verbose_name=_("Context"), null=True, blank=True)

    redirect_url = models.URLField(_("Redirect URL"), null=True, blank=True)
    target_id = models.PositiveIntegerField(verbose_name=_("Target id"), null=True, blank=True)

    send_to_all = models.BooleanField(_("Send to all"), default=False)
    receivers = models.ManyToManyField(
        to="users.User",
        verbose_name=_("Receivers"),
        related_name="+",
        blank=True
    )
    event_type = models.CharField(
        max_length=100,
        choices=NotificationDetailedEventTypes.choices,
        null=True,
        blank=True,
    )

    is_sent = models.BooleanField(_("Is Sent"), default=False)
    sent_at = models.DateTimeField(_("Sent At"), null=True, blank=True)

    def __str__(self):
        return f"{self.id} - {self.title}"

    @classmethod
    def make(cls, typ, event_type, context, target_id=None, sent_to_all=False, receivers=None, context_by_lang=None):
        try:
            template = NotificationTemplate.objects.get(type=event_type)
        except NotificationTemplate.DoesNotExist:
            logger.error(
                "NotificationTemplate topilmadi: type=%s — bildirishnoma yuborilmadi",
                event_type,
            )
            return None

        base_title = template.title_uz or template.title or ""
        base_body = template.body_uz or template.body or ""

        def fmt(value, fallback, lang):
            lang_context = {**context, **(context_by_lang or {}).get(lang, {})}
            return (value or fallback).format(**lang_context)

        instance = cls(
            type=NotificationType.objects.get(type=typ),
            template=template,
            title_uz=fmt(template.title_uz, base_title, 'uz'),
            description_uz=fmt(template.body_uz, base_body, 'uz'),
            title_oz=fmt(template.title_oz, base_title, 'oz'),
            description_oz=fmt(template.body_oz, base_body, 'oz'),
            title_ru=fmt(template.title_ru, base_title, 'ru'),
            description_ru=fmt(template.body_ru, base_body, 'ru'),
            title_en=fmt(template.title_en, base_title, 'en'),
            description_en=fmt(template.body_en, base_body, 'en'),
            context=context,
            redirect_url=None,
            event_type=event_type,
            target_id=target_id,
            send_to_all=sent_to_all
        )
        instance.save()
        if receivers:
            instance.receivers.set(receivers)
        return instance

    @transaction.atomic
    def send(self):
        if self.is_sent:
            return

        if self.send_to_all:
            receivers = user_models.User.objects.filter(is_deleted=False, is_active=True)
        else:
            receivers = self.receivers.all()

        objs = []
        receiver_ids = []
        for receiver in receivers:
            obj = UserNotification(
                user=receiver,
                notification=self
            )
            objs.append(obj)
            receiver_ids.append(receiver.id)
        UserNotification.objects.bulk_create(objs)

        self.is_sent = True
        self.sent_at = timezone.now()
        self.save()
        self.send_push_notification(receivers)
        notification_utils.push_unread_count(receiver_ids)

    EVENT_TO_ROUTE = {
        "NEW_MESSAGE": ("chat_detail", "request_id"),
        "NEW_REQUEST": ("landlord_request_detail", "request_id"),
        "REQUEST_ACCEPTED": ("tenant_request_detail", "request_id"),
        "REQUEST_REJECTED": ("tenant_request_detail", "request_id"),
        "REQUEST_PENDING": ("tenant_request_detail", "request_id"),
        "NEW_PROPERTY": ("announcement_detail", "announcement_id"),
        "UPDATE_MODERATION_SENT": ("announcement_detail", "announcement_id"),
        "UPDATE_MODERATION_APPROVED": ("announcement_detail", "announcement_id"),
        "UPDATE_MODERATION_REJECTED": ("announcement_detail", "announcement_id"),
        "UPDATE_MODERATION_BLOCKED": ("announcement_detail", "announcement_id"),
        "PAYMENT_OVERDUE": ("tenant_request_detail", "request_id"),
        "PAYMENT_CONFIRMED": ("tenant_request_detail", "request_id"),
        "SCORING_COMPLETED": ("scoring_result", None),
        "SCORING_FAILED": ("scoring", None),
        "FILTER_MATCH": ("announcements_list", None),
        "TENANT_FEEDBACK": ("tenant_request_detail", "request_id"),
        "RECOMMENDATION_RECEIVED": ("reference_request", "recommendation_id"),
        "APP_VERSION_UPDATED": ("notifications", None),
        "NEWS_PUBLISHED": ("notifications", None),
        "PAYMENT_SUCCESS": ("notifications", None),
        "PAYMENT_FAILED": ("notifications", None),
        "PAYMENT_AUTH_CHECK": ("notifications", None),
        "NEW_CONTRACT": ("notifications", None),
        "ACCEPTED_CONTRACT": ("notifications", None),
        "REJECTED_CONTRACT": ("notifications", None),
        "READY_TO_CONTRACT": ("notifications", None),
    }

    def send_push_notification(self, receivers):
        event_type = self.template.type if self.template else None

        if event_type:
            mobile_category = DETAILED_TO_MOBILE_CATEGORY.get(event_type)
            if mobile_category:
                disabled_users = NotificationPreference.objects.filter(
                    user__in=receivers,
                    event_type=mobile_category,
                    enabled=False,
                ).values_list("user_id", flat=True)
                receivers = receivers.exclude(id__in=disabled_users)

        user_devices = user_models.Device.objects.filter(
            is_deleted=False,
            user__in=receivers,
        ).exclude(
            user___account_settings__push_notifications=False
        ).exclude(
            fcm_token__isnull=True
        ).exclude(
            fcm_token__exact=''
        ).select_related('user___account_settings')

        route_info = self.EVENT_TO_ROUTE.get(event_type, ("notifications", None))
        route, target_id_key = route_info

        target_id = ""
        if target_id_key and self.context:
            target_id = str(self.context.get(target_id_key, "") or "")
        if not target_id and self.target_id:
            target_id = str(self.target_id)

        button_name = (
                self.context.get('button_name')
                or (self.template.button_name if self.template and self.template.button_name else "")
        )

        data = {
            "route": route,
            "target_id": target_id,
            "button_name": button_name,
        }

        role = self.context.get("role") if self.context else None
        if role:
            data["role"] = str(role)

        messages = []
        for device in user_devices:
            account_settings = getattr(device.user, '_account_settings', None)
            lang = getattr(account_settings, 'lang', None) or device.lang or 'uz'
            if lang not in SUPPORTED_LANGS:
                lang = 'uz'
            title = getattr(self, f'title_{lang}', None) or getattr(self, 'title_uz', '') or self.title
            body = getattr(self, f'description_{lang}', None) or getattr(self, 'description_uz', '') or self.description

            messages.append(
                messaging.Message(
                    notification=messaging.Notification(title=title, body=body),
                    data=data,
                    token=device.fcm_token
                )
            )

        if not messages:
            return

        BATCH_LIMIT = 500
        for start in range(0, len(messages), BATCH_LIMIT):
            chunk = messages[start:start + BATCH_LIMIT]
            try:
                notification_utils.send_push_notification_bulk(chunk)
            except Exception as e:
                logger.warning(
                    "Push bulk send failed for chunk of %d tokens: %s",
                    len(chunk), e,
                )
                continue

    @property
    def short_description(self):
        if self.description:
            return self.description[:100]
        return None

    def save(self, *args, **kwargs):
        if self.template.type in [
            NotificationDetailedEventTypes.APP_VERSION_UPDATED,
            NotificationDetailedEventTypes.NEWS_PUBLISHED,
        ]:
            base_title = self.template.title_uz or self.template.title or ""
            base_body = self.template.body_uz or self.template.body or ""

            self.title_uz = (self.template.title_uz or base_title).format(**self.context)
            self.description_uz = (self.template.body_uz or base_body).format(**self.context)
            self.title_oz = (self.template.title_oz or base_title).format(**self.context)
            self.description_oz = (self.template.body_oz or base_body).format(**self.context)
            self.title_ru = (self.template.title_ru or base_title).format(**self.context)
            self.description_ru = (self.template.body_ru or base_body).format(**self.context)
            self.title_en = (self.template.title_en or base_title).format(**self.context)
            self.description_en = (self.template.body_en or base_body).format(**self.context)
        super().save(*args, **kwargs)


class UserNotification(BaseModel):
    class Meta:
        db_table = "user_notification"
        verbose_name = _("User Notification")
        verbose_name_plural = _("User Notifications")

    user = models.ForeignKey(
        to="users.User", verbose_name=_("User"), on_delete=models.CASCADE, related_name="notifications"
    )
    notification = models.ForeignKey(
        to="Notification",
        verbose_name=_("Notification"),
        on_delete=models.CASCADE,
        related_name="user_notifications",
    )
    is_read = models.BooleanField(_("Is Read"), default=False)
    read_at = models.DateTimeField(_("Read At"), null=True, blank=True)

    def __str__(self):
        return f"{self.user} - {self.notification}"

    def mark_as_read(self):
        self.is_read = True
        self.read_at = timezone.now()
        self.save(update_fields=["is_read", "read_at"])
        notification_utils.push_unread_count([self.user_id])


class NotificationPreference(BaseModel):
    class Meta:
        db_table = "notification_preference"
        verbose_name = "Notification Preference"
        verbose_name_plural = "Notification Preferences"
        unique_together = ("user", "event_type")

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="notification_preferences",
    )
    event_type = models.CharField(
        max_length=100,
        choices=NotificationDetailedEventTypes.choices,
    )
    enabled = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user} — {self.event_type} — {self.enabled}"