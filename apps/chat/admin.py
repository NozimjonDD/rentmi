from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from django.utils.html import format_html

from apps.chat.models import ChatRoom, Message, ChatMedia


# ──────────────────────────────────────────
# ChatRoom
# ──────────────────────────────────────────

@admin.register(ChatRoom)
class ChatRoomAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "chat_type", "participants_count", "property", "announcement", "is_active", "is_archived", "created_at",)
    list_display_links = ("id", "name",)
    list_filter = ("chat_type", "is_active", "is_archived",)
    search_fields = ("name", "property__address",)
    autocomplete_fields = ("rental_request", "property", "announcement", "participants",)
    list_select_related = ("property", "announcement", "rental_request",)
    exclude = ("is_deleted", "deleted_at",)
    readonly_fields = ("created_at", "updated_at",)
    date_hierarchy = "created_at"
    list_per_page = 25
    show_full_result_count = False

    fieldsets = (
        (_("Room Info"), {
            "fields": (
                "name",
                "chat_type",
                "participants",
            ),
        }),
        (_("Linked Entities"), {
            "fields": (
                "rental_request",
                "property",
                "announcement",
            ),
        }),
        (_("Status"), {
            "fields": (("is_active", "is_archived"),),
        }),
        (_("Timestamps"), {
            "fields": (("created_at", "updated_at"),),
            "classes": ("collapse",),
        }),
    )

    def get_queryset(self, request):
        from django.db.models import Count
        return (
            super().get_queryset(request)
            .select_related("property", "announcement", "rental_request")
            .annotate(_participants_count=Count("participants"))
        )

    @admin.display(description=_("Participants"), ordering="_participants_count")
    def participants_count(self, obj):
        return obj._participants_count


# ──────────────────────────────────────────
# Message
# ──────────────────────────────────────────

@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "chat_room", "sender", "message_type", "short_content", "is_read", "created_at",)
    list_display_links = ("id",)
    list_filter = ("message_type", "is_read",)
    search_fields = ("id", "sender__phone_number", "chat_room__id",)
    autocomplete_fields = ("chat_room", "sender", "read_by",)
    list_select_related = ("chat_room", "sender", "read_by",)
    exclude = ("is_deleted", "deleted_at",)
    readonly_fields = ("created_at", "updated_at",)
    date_hierarchy = "created_at"
    list_per_page = 25
    show_full_result_count = False
    actions = ["mark_as_read"]

    fieldsets = (
        (_("Message"), {
            "fields": (
                ("chat_room", "sender"),
                "message_type",
                "content",
                "file",
            ),
        }),
        (_("Status"), {
            "fields": (
                ("is_read", "read_by"),
            ),
        }),
        (_("Timestamps"), {
            "fields": (("created_at", "updated_at"),),
            "classes": ("collapse",),
        }),
    )

    @admin.display(description=_("Content"))
    def short_content(self, obj):
        return f"{obj.message_type} — {obj.created_at:%Y-%m-%d %H:%M}"

    @admin.action(description=_("Mark selected messages as read"))
    def mark_as_read(self, request, queryset):
        updated = queryset.filter(is_read=False).update(is_read=True, read_by=request.user)
        self.message_user(request, _("%d message(s) marked as read.") % updated)


# ──────────────────────────────────────────
# ChatMedia
# ──────────────────────────────────────────

@admin.register(ChatMedia)
class ChatMediaAdmin(admin.ModelAdmin):
    list_display = ("id", "type", "file_preview", "created_at",)
    list_display_links = ("id",)
    list_filter = ("type",)
    exclude = ("is_deleted", "deleted_at",)
    readonly_fields = ("created_at", "updated_at",)
    list_per_page = 25
    show_full_result_count = False

    fieldsets = (
        (None, {
            "fields": ("type", "file"),
        }),
        (_("Timestamps"), {
            "fields": (("created_at", "updated_at"),),
            "classes": ("collapse",),
        }),
    )

    @admin.display(description=_("Preview"))
    def file_preview(self, obj):
        if obj.file:
            if obj.type == "image":
                return format_html(
                    '<img src="{}" width="60" height="60" class="admin-thumb" style="object-fit:cover;">',
                    obj.file.url,
                )
            return format_html('<a href="{}" target="_blank">{}</a>', obj.file.url, obj.file.name.split("/")[-1])
        return "-"
