"""
Data migration: seed default ReportReason rows.

These reasons cover the four content types (announcement, user, message, review).
Running `migrate --fake` on existing data is safe — the seed is idempotent via
get_or_create, so re-running won't duplicate rows.
"""
from django.db import migrations


SEED_REASONS = [
    # ── Spam / misleading ────────────────────────────────────────────────
    {
        "code": "spam_duplicate",
        "category": "spam",
        "label": "Takroriy e'lon",
        "description": "E'lon bir necha marta joylashtirilgan yoki dublikat hisoblanadi.",
        "applies_to_announcement": True,
        "applies_to_user": False,
        "applies_to_message": True,
        "applies_to_review": False,
        "display_order": 10,
    },
    {
        "code": "spam_misleading_price",
        "category": "spam",
        "label": "Noto'g'ri narx",
        "description": "Ko'rsatilgan narx haqiqiy narxdan sezilarli darajada farq qiladi.",
        "applies_to_announcement": True,
        "applies_to_user": False,
        "applies_to_message": False,
        "applies_to_review": False,
        "display_order": 20,
    },
    {
        "code": "spam_fake_listing",
        "category": "fraud",
        "label": "Soxta e'lon yoki firibgarlik",
        "description": "E'lon mavjud bo'lmagan mulk yoki xizmat haqida.",
        "applies_to_announcement": True,
        "applies_to_user": True,
        "applies_to_message": False,
        "applies_to_review": False,
        "display_order": 30,
    },
    # ── Abusive / harassing ──────────────────────────────────────────────
    {
        "code": "abusive_harassment",
        "category": "abusive",
        "label": "Bezovta qilish yoki tahdid",
        "description": "Foydalanuvchi boshqalarga nisbatan tahdidlar yoki bezovta qiluvchi xabarlar yubormoqda.",
        "applies_to_announcement": False,
        "applies_to_user": True,
        "applies_to_message": True,
        "applies_to_review": False,
        "display_order": 10,
    },
    {
        "code": "abusive_hate_speech",
        "category": "abusive",
        "label": "Nafrat nutqi",
        "description": "Irq, din, jins yoki boshqa belgilar asosida kamsituvchi kontent.",
        "applies_to_announcement": True,
        "applies_to_user": True,
        "applies_to_message": True,
        "applies_to_review": True,
        "display_order": 20,
    },
    # ── Inappropriate content ────────────────────────────────────────────
    {
        "code": "inappropriate_adult",
        "category": "inappropriate",
        "label": "Kattalar uchun kontent",
        "description": "Fotosuratlar yoki matn uy ijarasi platformasiga mos emas.",
        "applies_to_announcement": True,
        "applies_to_user": False,
        "applies_to_message": True,
        "applies_to_review": False,
        "display_order": 10,
    },
    {
        "code": "inappropriate_wrong_category",
        "category": "inappropriate",
        "label": "Noto'g'ri kategoriya",
        "description": "E'lon noto'g'ri kategoriyada joylashtirilgan.",
        "applies_to_announcement": True,
        "applies_to_user": False,
        "applies_to_message": False,
        "applies_to_review": False,
        "display_order": 20,
    },
    # ── Impersonation ─────────────────────────────────────────────────────
    {
        "code": "impersonation",
        "category": "impersonation",
        "label": "Boshqa shaxsni taqlid qilish",
        "description": "Foydalanuvchi boshqa shaxs yoki tashkilot nomidan ish ko'rmoqda.",
        "applies_to_announcement": False,
        "applies_to_user": True,
        "applies_to_message": False,
        "applies_to_review": False,
        "display_order": 10,
    },
    # ── Fraud / scam ─────────────────────────────────────────────────────
    {
        "code": "fraud_advance_payment",
        "category": "fraud",
        "label": "Oldindan to'lov firibgarligi",
        "description": "Ijaraga olishdan oldin naqd pul yoki bank o'tkazmasi talab qilinmoqda.",
        "applies_to_announcement": True,
        "applies_to_user": True,
        "applies_to_message": True,
        "applies_to_review": False,
        "display_order": 40,
    },
    # ── Review specific ───────────────────────────────────────────────────
    {
        "code": "review_fake",
        "category": "spam",
        "label": "Soxta sharh",
        "description": "Bu sharh haqiqiy tajribaga asoslanmaydi.",
        "applies_to_announcement": False,
        "applies_to_user": False,
        "applies_to_message": False,
        "applies_to_review": True,
        "display_order": 10,
    },
    {
        "code": "review_offensive",
        "category": "abusive",
        "label": "Haqoratli sharh",
        "description": "Sharh haqoratli yoki kamsituvchi so'zlarni o'z ichiga oladi.",
        "applies_to_announcement": False,
        "applies_to_user": False,
        "applies_to_message": False,
        "applies_to_review": True,
        "display_order": 20,
    },
    # ── Catch-all ─────────────────────────────────────────────────────────
    {
        "code": "other",
        "category": "other",
        "label": "Boshqa sabab",
        "description": "",
        "applies_to_announcement": True,
        "applies_to_user": True,
        "applies_to_message": True,
        "applies_to_review": True,
        "display_order": 999,
    },
]


def seed_reasons(apps, schema_editor):
    ReportReason = apps.get_model("moderation", "ReportReason")
    for data in SEED_REASONS:
        ReportReason.objects.get_or_create(
            code=data["code"],
            defaults={k: v for k, v in data.items() if k != "code"},
        )


def unseed_reasons(apps, schema_editor):
    ReportReason = apps.get_model("moderation", "ReportReason")
    codes = [r["code"] for r in SEED_REASONS]
    ReportReason.objects.filter(code__in=codes).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("moderation", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_reasons, reverse_code=unseed_reasons),
    ]
