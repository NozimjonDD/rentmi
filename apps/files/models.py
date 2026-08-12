from django.db import models
from django.utils.translation import gettext_lazy as _

from project_backend.models import BaseModel


class File(BaseModel):
    """Universal file metadata table.

    Standalone module: no FK references from other apps yet. After the
    upload pipeline has been validated end-to-end, other models will
    consolidate their ImageField/FileField columns into FK references
    to this table.
    """

    original_name = models.CharField(
        _("Original filename"), max_length=255,
    )
    storage_key = models.CharField(
        _("Storage key"), max_length=512, unique=True,
    )
    content_type = models.CharField(
        _("MIME type"), max_length=128, blank=True, default="",
    )
    size = models.PositiveBigIntegerField(
        _("File size (bytes)"),
    )
    extension = models.CharField(
        _("Extension"), max_length=20, blank=True, default="",
    )
    checksum = models.CharField(
        _("SHA-256 checksum"), max_length=64, blank=True, default="",
        db_index=True,
    )
    is_public = models.BooleanField(
        _("Public"), default=True, db_index=True,
    )
    uploaded_by = models.ForeignKey(
        "users.User",
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="uploaded_files",
        verbose_name=_("Uploaded by"),
    )

    class Meta:
        db_table = "files"
        ordering = ("-created_at",)
        verbose_name = _("File")
        verbose_name_plural = _("Files")
        indexes = [
            models.Index(fields=["uploaded_by", "-created_at"], name="files_uploader_idx"),
            models.Index(fields=["content_type"], name="files_ctype_idx"),
        ]

    def __str__(self):
        return f"{self.original_name} ({self.storage_key})"

    @property
    def url(self) -> str:
        """Resolve the file URL.

        Public files: stable URL on the public bucket (or local /media/ in dev).
        Private files: presigned URL with a 5-minute TTL when S3 is on,
        or a local /media/ URL in dev (no presigning needed).
        """
        from django.conf import settings
        from django.core.files.storage import default_storage

        if not getattr(settings, "USE_S3_STORAGE", False):
            return default_storage.url(self.storage_key)

        from apps.common.storages import PublicMediaStorage, PrivateMediaStorage
        backend = PublicMediaStorage() if self.is_public else PrivateMediaStorage()
        return backend.url(self.storage_key)
