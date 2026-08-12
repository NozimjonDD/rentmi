from django.contrib import admin

from apps.moderation.models import ContentReport, ReportReason, UserBlock
from apps.property.admin import make_i18n_form


@admin.register(ReportReason)
class ReportReasonAdmin(admin.ModelAdmin):
    form = make_i18n_form(
        ReportReason, i18n_fields=("label_json", "description_json")
    )
    list_display = (
        "code",
        "category",
        "label",
        "display_order",
        "is_active",
        "applies_to_announcement",
        "applies_to_user",
        "applies_to_message",
        "applies_to_review",
    )
    list_filter = ("category", "is_active")
    search_fields = ("code", "label")
    ordering = ("category", "display_order")
    readonly_fields = ("created_at", "updated_at")
    list_per_page = 50


@admin.register(ContentReport)
class ContentReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "reporter",
        "content_type",
        "object_id",
        "reason",
        "status",
        "created_at",
        "sla_deadline",
        "reviewed_by",
    )
    list_filter = ("status", "content_type")
    search_fields = ("reporter__phone_number", "reporter__first_name", "reason__code")
    readonly_fields = (
        "created_at",
        "updated_at",
        "reporter_ip",
        "reporter_device_id",
        "sla_deadline",
    )
    raw_id_fields = ("reporter", "reason")
    autocomplete_fields = ("reported_user", "reviewed_by")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    list_per_page = 25


@admin.register(UserBlock)
class UserBlockAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "blocker",
        "blocked_user",
        "reason",
        "is_deleted",
        "created_at",
    )
    list_filter = ("reason", "is_deleted")
    search_fields = (
        "blocker__phone_number",
        "blocker__first_name",
        "blocked_user__phone_number",
        "blocked_user__first_name",
    )
    readonly_fields = ("created_at", "updated_at")
    raw_id_fields = ("blocker", "blocked_user")
    date_hierarchy = "created_at"
    list_per_page = 25
