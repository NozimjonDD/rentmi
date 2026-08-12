from django.contrib import admin

from .models import File


@admin.register(File)
class FileAdmin(admin.ModelAdmin):
    list_display = (
        "id", "original_name", "content_type", "size",
        "is_public", "uploaded_by", "created_at",
    )
    list_filter = ("is_public", "content_type", "is_deleted")
    search_fields = ("original_name", "storage_key", "checksum")
    readonly_fields = (
        "original_name", "storage_key", "content_type", "size",
        "extension", "checksum", "is_public", "uploaded_by",
        "created_at", "updated_at", "deleted_at",
    )
    list_per_page = 50
