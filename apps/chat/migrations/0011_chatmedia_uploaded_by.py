"""Add ChatMedia.uploaded_by ownership tracking.

Without this field a malicious client could send a WebSocket
`file_ids=[other_users_id]` payload and have someone else's image broadcast
into a chat they're in. The consumer now filters file_ids by `uploaded_by =
self.user`; legacy rows (uploaded_by=NULL) are still allowed during the
transition since their original uploader is unknown.
"""
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('chat', '0010_message_read_by_to_m2m'),
    ]

    operations = [
        migrations.AddField(
            model_name='chatmedia',
            name='uploaded_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.deletion.SET_NULL,
                related_name='chat_media_uploads',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddIndex(
            model_name='chatmedia',
            index=models.Index(
                fields=['uploaded_by', '-created_at'],
                name='chat_media_uploade_idx',
            ),
        ),
    ]
