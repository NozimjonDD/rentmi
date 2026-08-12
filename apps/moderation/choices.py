from django.db import models
from django.utils.translation import gettext_lazy as _


class ReportReasonCategory(models.TextChoices):
    SPAM = "spam", _("Spam or misleading")
    ABUSIVE = "abusive", _("Abusive or harassing")
    INAPPROPRIATE = "inappropriate", _("Inappropriate content")
    FRAUD = "fraud", _("Fraud or scam")
    IMPERSONATION = "impersonation", _("Impersonation")
    COPYRIGHT = "copyright", _("Copyright infringement")
    OTHER = "other", _("Other")


class ReportStatusChoices(models.TextChoices):
    PENDING = "pending", _("Pending review")
    UNDER_REVIEW = "under_review", _("Under review")
    APPROVED = "approved", _("Approved — content removed")
    REJECTED = "rejected", _("Rejected — no violation")
    AUTO_FLAGGED = "auto_flagged", _("Auto-flagged — SLA breach")


class BlockReasonChoices(models.TextChoices):
    HARASSMENT = "harassment", _("Harassment")
    SPAM = "spam", _("Spam")
    INAPPROPRIATE = "inappropriate", _("Inappropriate behavior")
    UNWANTED_CONTACT = "unwanted_contact", _("Unwanted contact")
    OTHER = "other", _("Other")
