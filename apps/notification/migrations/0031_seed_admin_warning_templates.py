# ADMIN_MANUAL_NOTIFY va ANNOUNCEMENT_WARNING template'lari seed'da yo'q edi —
# Notification.make() ularni topolmay jim None qaytarar, admin yuborgan
# bildirishnoma va ogohlantirishlar userga yetib bormasdi (QA #4, #12).
# Mavjud bazalarga idempotent qo'shiladi; yangi muhitlar seed_data'dan oladi.
from django.db import migrations

TEMPLATES = [
    {
        "type": "ADMIN_MANUAL_NOTIFY",
        "title": {"uz": "{title}", "oz": "{title}", "ru": "{title}", "en": "{title}"},
        "body": {"uz": "{body}", "oz": "{body}", "ru": "{body}", "en": "{body}"},
        "route": None,
        "button": {"uz": "Ko'rish", "oz": "Кўриш", "ru": "Посмотреть", "en": "View"},
    },
    {
        "type": "ANNOUNCEMENT_WARNING",
        "title": {
            "uz": "E'lon bo'yicha ogohlantirish",
            "oz": "Эълон бўйича огоҳлантириш",
            "ru": "Предупреждение по объявлению",
            "en": "Announcement warning",
        },
        "body": {"uz": "{message}", "oz": "{message}", "ru": "{message}", "en": "{message}"},
        "route": "announcements/detail/",
        "button": {"uz": "Ko'rish", "oz": "Кўриш", "ru": "Посмотреть", "en": "View"},
    },
]


def seed_templates(apps, schema_editor):
    NotificationTemplate = apps.get_model("notification", "NotificationTemplate")
    for t in TEMPLATES:
        if NotificationTemplate.objects.filter(type=t["type"], is_deleted=False).exists():
            continue
        NotificationTemplate.objects.create(
            type=t["type"],
            title=t["title"]["en"],
            title_uz=t["title"]["uz"],
            title_oz=t["title"]["oz"],
            title_ru=t["title"]["ru"],
            title_en=t["title"]["en"],
            body=t["body"]["en"],
            body_uz=t["body"]["uz"],
            body_oz=t["body"]["oz"],
            body_ru=t["body"]["ru"],
            body_en=t["body"]["en"],
            route=t["route"],
            button_name=t["button"]["en"],
            button_name_uz=t["button"]["uz"],
            button_name_oz=t["button"]["oz"],
            button_name_ru=t["button"]["ru"],
            button_name_en=t["button"]["en"],
        )


def unseed_templates(apps, schema_editor):
    NotificationTemplate = apps.get_model("notification", "NotificationTemplate")
    NotificationTemplate.objects.filter(
        type__in=[t["type"] for t in TEMPLATES]
    ).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("notification", "0030_alter_notificationpreference_event_type_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_templates, unseed_templates),
    ]
