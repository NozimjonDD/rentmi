from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from django.utils.html import format_html

from . import models


# ──────────────────────────────────────────
# NotificationType
# ──────────────────────────────────────────

@admin.register(models.NotificationType)
class NotificationTypeAdmin(admin.ModelAdmin):
    list_display = ("id", "icon_html", "name", "type", "created_at",)
    list_display_links = ("name",)
    search_fields = ("name", "type",)
    list_filter = ("type",)
    exclude = ("is_deleted", "deleted_at", "name",)
    readonly_fields = ("created_at", "updated_at",)
    list_per_page = 25
    show_full_result_count = False

    fieldsets = (
        (_("Type Info"), {
            "fields": ("type", "name_uz", "name_oz", "name_ru", "name_en"),
        }),
        (_("Media"), {
            "fields": ("icon", "image"),
        }),
        (_("Timestamps"), {
            "fields": (("created_at", "updated_at"),),
            "classes": ("collapse",),
        }),
    )

    def icon_html(self, obj):
        if obj.icon:
            return format_html(
                '<img src="{}" width="50" height="50" style="border-radius:4px;" />',
                obj.icon.url,
            )
        return "-"
    icon_html.short_description = _("Icon")


# ──────────────────────────────────────────
# NotificationTemplate
# ──────────────────────────────────────────

@admin.register(models.NotificationTemplate)
class NotificationTemplateAdmin(admin.ModelAdmin):
    list_display = ("type", "title", "created_at", "id",)
    list_display_links = ("type", "id",)
    search_fields = ("title", "id",)
    list_filter = ("type",)
    exclude = ("is_deleted", "deleted_at", "title", "body", "button_name",)
    readonly_fields = ("created_at", "updated_at",)
    list_per_page = 25
    show_full_result_count = False

    fieldsets = (
        (_("Template Setup"), {
            "fields": ("type", "route"),
        }),
        (_("Uzbek (Latin)"), {
            "fields": ("title_uz", "body_uz", "button_name_uz"),
        }),
        (_("Uzbek (Cyrillic)"), {
            "fields": ("title_oz", "body_oz", "button_name_oz"),
            "classes": ("collapse",),
        }),
        (_("Russian"), {
            "fields": ("title_ru", "body_ru", "button_name_ru"),
            "classes": ("collapse",),
        }),
        (_("English"), {
            "fields": ("title_en", "body_en", "button_name_en"),
            "classes": ("collapse",),
        }),
        (_("Timestamps"), {
            "fields": (("created_at", "updated_at"),),
            "classes": ("collapse",),
        }),
    )


# ──────────────────────────────────────────
# Notification
# ──────────────────────────────────────────

@admin.action(description="Send selected notifications")
def send_notifications(modeladmin, request, queryset):
    for notification in queryset:
        if notification.is_sent:
            continue
        notification.send()
    modeladmin.message_user(request, "Notifications sent successfully.")


@admin.register(models.Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "id", "title", "type", "template",
        "send_to_all", "is_sent_indicator", "sent_at", "created_at",
    )
    list_display_links = ("id", "title",)
    search_fields = ("title", "id",)
    list_filter = ("type", "is_sent", "send_to_all",)
    autocomplete_fields = ("type", "template", "receivers",)
    exclude = ("is_deleted", "deleted_at", "title", "description",)
    actions = [send_notifications]
    save_on_top = True
    date_hierarchy = "created_at"
    readonly_fields = ("is_sent", "sent_at", "created_at", "updated_at",)
    list_per_page = 25
    show_full_result_count = False

    fieldsets = (
        (_("Setup"), {
            "fields": (
                ("type", "template"),
                ("send_to_all", "receivers"),
                ("redirect_url", "target_id"),
                "context",
            ),
        }),
        (_("Uzbek (Latin)"), {
            "fields": ("title_uz", "description_uz"),
        }),
        (_("Uzbek (Cyrillic)"), {
            "fields": ("title_oz", "description_oz"),
            "classes": ("collapse",),
        }),
        (_("Russian"), {
            "fields": ("title_ru", "description_ru"),
            "classes": ("collapse",),
        }),
        (_("English"), {
            "fields": ("title_en", "description_en"),
            "classes": ("collapse",),
        }),
        (_("Delivery"), {
            "fields": (("is_sent", "sent_at"),),
        }),
        (_("Timestamps"), {
            "fields": (("created_at", "updated_at"),),
            "classes": ("collapse",),
        }),
    )

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("type", "template")
        if request.resolver_match and request.resolver_match.url_name.endswith("_changelist"):
            qs = qs.defer("description", "context")
        return qs

    @admin.display(description=_("Sent?"), boolean=False, ordering="is_sent")
    def is_sent_indicator(self, obj):
        if obj.is_sent:
            return format_html('<span class="status-badge completed">Sent</span>')
        return format_html('<span class="status-badge pending">Pending</span>')


# ──────────────────────────────────────────
# UserNotification
# ──────────────────────────────────────────

@admin.action(description=_("Mark selected as read"))
def mark_notifications_read(modeladmin, request, queryset):
    from django.utils import timezone
    updated = queryset.filter(is_read=False).update(is_read=True, read_at=timezone.now())
    modeladmin.message_user(request, _("%(count)d notification(s) marked as read.") % {"count": updated})


@admin.register(models.UserNotification)
class UserNotificationAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "notification", "is_read", "read_at", "created_at",)
    list_display_links = ("id", "user", "notification",)
    search_fields = ("notification__title", "user__phone_number",)
    list_filter = ("is_read",)
    autocomplete_fields = ("user", "notification",)
    list_select_related = ("user", "notification",)
    exclude = ("is_deleted", "deleted_at",)
    readonly_fields = ("is_read", "read_at", "created_at", "updated_at",)
    date_hierarchy = "created_at"
    actions = [mark_notifications_read]
    list_per_page = 25
    show_full_result_count = False

    fieldsets = (
        (None, {
            "fields": (
                ("user", "notification"),
                ("is_read", "read_at"),
            ),
        }),
        (_("Timestamps"), {
            "fields": (("created_at", "updated_at"),),
            "classes": ("collapse",),
        }),
    )


@admin.register(models.NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        "id", "user", "event_type", "enabled",
    )