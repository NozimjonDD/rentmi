from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.db.models.expressions


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("contenttypes", "0002_remove_content_type_name"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReportReason",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        auto_now_add=True, db_index=True, verbose_name="Date"
                    ),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="Updated at"),
                ),
                (
                    "is_deleted",
                    models.BooleanField(
                        default=False, db_index=True, verbose_name="Is deleted"
                    ),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="Deleted at"
                    ),
                ),
                (
                    "code",
                    models.SlugField(
                        max_length=64,
                        unique=True,
                        verbose_name="code",
                        help_text="Machine-readable identifier used by the mobile client.",
                    ),
                ),
                (
                    "category",
                    models.CharField(
                        choices=[
                            ("spam", "Spam or misleading"),
                            ("abusive", "Abusive or harassing"),
                            ("inappropriate", "Inappropriate content"),
                            ("fraud", "Fraud or scam"),
                            ("impersonation", "Impersonation"),
                            ("copyright", "Copyright infringement"),
                            ("other", "Other"),
                        ],
                        db_index=True,
                        max_length=32,
                        verbose_name="category",
                    ),
                ),
                (
                    "label",
                    models.CharField(max_length=200, verbose_name="label"),
                ),
                (
                    "description",
                    models.TextField(blank=True, verbose_name="description"),
                ),
                (
                    "applies_to_announcement",
                    models.BooleanField(
                        default=False, verbose_name="applies to announcement"
                    ),
                ),
                (
                    "applies_to_user",
                    models.BooleanField(
                        default=False, verbose_name="applies to user"
                    ),
                ),
                (
                    "applies_to_message",
                    models.BooleanField(
                        default=False, verbose_name="applies to message"
                    ),
                ),
                (
                    "applies_to_review",
                    models.BooleanField(
                        default=False, verbose_name="applies to review"
                    ),
                ),
                (
                    "display_order",
                    models.PositiveIntegerField(
                        default=100, verbose_name="display order"
                    ),
                ),
                (
                    "is_active",
                    models.BooleanField(default=True, verbose_name="is active"),
                ),
            ],
            options={
                "verbose_name": "report reason",
                "verbose_name_plural": "report reasons",
                "db_table": "moderation_report_reason",
                "ordering": ["category", "display_order", "id"],
            },
        ),
        migrations.CreateModel(
            name="ContentReport",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        auto_now_add=True, db_index=True, verbose_name="Date"
                    ),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="Updated at"),
                ),
                (
                    "is_deleted",
                    models.BooleanField(
                        default=False, db_index=True, verbose_name="Is deleted"
                    ),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="Deleted at"
                    ),
                ),
                (
                    "object_id",
                    models.PositiveBigIntegerField(verbose_name="object id"),
                ),
                (
                    "description",
                    models.TextField(blank=True, verbose_name="description"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending review"),
                            ("under_review", "Under review"),
                            ("approved", "Approved — content removed"),
                            ("rejected", "Rejected — no violation"),
                            ("auto_flagged", "Auto-flagged — SLA breach"),
                        ],
                        db_index=True,
                        default="pending",
                        max_length=20,
                        verbose_name="status",
                    ),
                ),
                (
                    "sla_deadline",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="SLA deadline"
                    ),
                ),
                (
                    "reviewed_at",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="reviewed at"
                    ),
                ),
                (
                    "admin_notes",
                    models.TextField(blank=True, verbose_name="admin notes"),
                ),
                (
                    "reporter_ip",
                    models.GenericIPAddressField(
                        blank=True, null=True, verbose_name="reporter IP"
                    ),
                ),
                (
                    "reporter_device_id",
                    models.CharField(
                        blank=True,
                        max_length=128,
                        verbose_name="reporter device ID",
                    ),
                ),
                (
                    "content_type",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        to="contenttypes.contenttype",
                        verbose_name="content type",
                    ),
                ),
                (
                    "reason",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="reports",
                        to="moderation.reportreason",
                        verbose_name="reason",
                    ),
                ),
                (
                    "reported_user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reports_against",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="reported user",
                    ),
                ),
                (
                    "reporter",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="submitted_reports",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="reporter",
                    ),
                ),
                (
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="reviewed_reports",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="reviewed by",
                    ),
                ),
            ],
            options={
                "verbose_name": "content report",
                "verbose_name_plural": "content reports",
                "db_table": "moderation_content_report",
            },
        ),
        migrations.AddIndex(
            model_name="contentreport",
            index=models.Index(
                fields=["status", "-created_at"],
                name="moderation__status_created_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="contentreport",
            index=models.Index(
                fields=["content_type", "object_id"],
                name="moderation__ct_object_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="contentreport",
            index=models.Index(
                fields=["reporter", "-created_at"],
                name="moderation__reporter_created_idx",
            ),
        ),
        migrations.CreateModel(
            name="UserBlock",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(
                        auto_now_add=True, db_index=True, verbose_name="Date"
                    ),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="Updated at"),
                ),
                (
                    "is_deleted",
                    models.BooleanField(
                        default=False, db_index=True, verbose_name="Is deleted"
                    ),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="Deleted at"
                    ),
                ),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("harassment", "Harassment"),
                            ("spam", "Spam"),
                            ("inappropriate", "Inappropriate behavior"),
                            ("unwanted_contact", "Unwanted contact"),
                            ("other", "Other"),
                        ],
                        default="other",
                        max_length=20,
                        verbose_name="reason",
                    ),
                ),
                (
                    "description",
                    models.TextField(blank=True, verbose_name="description"),
                ),
                (
                    "blocker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="blocks_made",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="blocker",
                    ),
                ),
                (
                    "blocked_user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="blocks_received",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="blocked user",
                    ),
                ),
            ],
            options={
                "verbose_name": "user block",
                "verbose_name_plural": "user blocks",
                "db_table": "moderation_user_block",
            },
        ),
        migrations.AddConstraint(
            model_name="userblock",
            constraint=models.UniqueConstraint(
                condition=models.Q(is_deleted=False),
                fields=["blocker", "blocked_user"],
                name="unique_active_block",
            ),
        ),
        migrations.AddConstraint(
            model_name="userblock",
            constraint=models.CheckConstraint(
                condition=~models.Q(
                    blocker=django.db.models.expressions.F("blocked_user")
                ),
                name="cannot_block_self",
            ),
        ),
        migrations.AddIndex(
            model_name="userblock",
            index=models.Index(
                fields=["blocker", "is_deleted"],
                name="moderation__blocker_deleted_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="userblock",
            index=models.Index(
                fields=["blocked_user", "is_deleted"],
                name="moderation__blocked_user_deleted_idx",
            ),
        ),
    ]
