"""Convert Message.read_by from ForeignKey to ManyToManyField.

Background: Message.read_by was a single-user FK that always pointed at the
sender (per save_message in the WebSocket consumer). The original intent was
to track every reader of a message — read receipts only make sense as a
many-to-many relationship — so this migration:

  1. Snapshots the existing read_by_id values into a temporary column
     so we can preserve at least the sender-as-reader entries.
  2. Drops the FK.
  3. Re-adds read_by as a M2M.
  4. Re-populates the M2M from the snapshot, then drops the temp column.

State after migration: every message that had a read_by_id pointer now has
that user in its read_by M2M set. New code in consumers.py / views.py uses
the M2M API (`message.read_by.add(user)`).
"""
from django.conf import settings
from django.db import migrations, models


def snapshot_read_by(apps, schema_editor):
    """Copy current read_by_id into the temp column before the FK is dropped."""
    Message = apps.get_model('chat', 'Message')
    # Use raw UPDATE — schema editor has not yet altered the column.
    schema_editor.execute(
        "UPDATE chat_message SET _read_by_legacy_id = read_by_id "
        "WHERE read_by_id IS NOT NULL"
    )


def restore_read_by(apps, schema_editor):
    """After the M2M field is created, populate it from the snapshot column."""
    Message = apps.get_model('chat', 'Message')
    through = Message.read_by.through  # auto-generated join table
    rows = []
    for mid, uid in Message.objects.exclude(
        _read_by_legacy_id__isnull=True
    ).values_list('id', '_read_by_legacy_id'):
        rows.append(through(message_id=mid, user_id=uid))
    if rows:
        through.objects.bulk_create(rows, ignore_conflicts=True)


class Migration(migrations.Migration):

    dependencies = [
        ('chat', '0009_alter_chatmedia_created_at_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # Step 1: stash the FK id alongside the FK column so we can rehydrate
        # the M2M after dropping the FK. The temp column is removed at the end.
        migrations.AddField(
            model_name='message',
            name='_read_by_legacy_id',
            field=models.BigIntegerField(null=True, blank=True),
        ),
        migrations.RunPython(snapshot_read_by, migrations.RunPython.noop),

        # Step 2: drop the old FK.
        migrations.RemoveField(
            model_name='message',
            name='read_by',
        ),

        # Step 3: add the new M2M.
        migrations.AddField(
            model_name='message',
            name='read_by',
            field=models.ManyToManyField(
                blank=True,
                related_name='read_messages',
                to=settings.AUTH_USER_MODEL,
            ),
        ),

        # Step 4: rehydrate from the snapshot, then drop the helper column.
        migrations.RunPython(restore_read_by, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name='message',
            name='_read_by_legacy_id',
        ),
    ]
