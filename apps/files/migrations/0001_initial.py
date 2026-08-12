import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="File",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="Date")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Updated at")),
                ("is_deleted", models.BooleanField(db_index=True, default=False, verbose_name="Is deleted")),
                ("deleted_at", models.DateTimeField(blank=True, null=True, verbose_name="Deleted at")),
                ("original_name", models.CharField(max_length=255, verbose_name="Original filename")),
                ("storage_key", models.CharField(max_length=512, unique=True, verbose_name="Storage key")),
                ("content_type", models.CharField(blank=True, default="", max_length=128, verbose_name="MIME type")),
                ("size", models.PositiveBigIntegerField(verbose_name="File size (bytes)")),
                ("extension", models.CharField(blank=True, default="", max_length=20, verbose_name="Extension")),
                ("checksum", models.CharField(blank=True, db_index=True, default="", max_length=64, verbose_name="SHA-256 checksum")),
                ("is_public", models.BooleanField(db_index=True, default=True, verbose_name="Public")),
                (
                    "uploaded_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="uploaded_files",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Uploaded by",
                    ),
                ),
            ],
            options={
                "db_table": "files",
                "verbose_name": "File",
                "verbose_name_plural": "Files",
                "ordering": ("-created_at",),
            },
        ),
        migrations.AddIndex(
            model_name="file",
            index=models.Index(fields=["uploaded_by", "-created_at"], name="files_uploader_idx"),
        ),
        migrations.AddIndex(
            model_name="file",
            index=models.Index(fields=["content_type"], name="files_ctype_idx"),
        ),
    ]
