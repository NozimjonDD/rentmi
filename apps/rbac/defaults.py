"""RBAC katalog va rol-default grantlar — seed va signal'lar uchun yagona manba.

O'zgartirganda: `python manage.py seed_rbac` idempotent sinxronlaydi
(yangi modul/amal/juftlik qo'shadi, mavjudini o'chirmaydi).
"""

# Modullar (core-service `role.short_code` analogi)
MODULES = [
    # (short_code, name, sort_order)
    ("MODERATION", "E'lonlar moderatsiyasi", 10),
    ("CATALOGS", "Kataloglar", 20),
    ("USERS", "Foydalanuvchi boshqaruvi", 30),
    ("EMPLOYEES", "Xodimlar boshqaruvi", 40),
    ("REPORTS", "Hisobotlar", 50),
    ("BILLING", "To'lovlar nazorati", 60),
    ("INTEGRATIONS", "Integratsiyalar", 70),
    ("TICKETS", "Support ticketlar", 80),
    ("AUDIT", "Audit jurnali", 90),
    ("NOTIFICATIONS", "Bildirishnomalar", 100),
    ("SETTINGS", "Tizim sozlamalari", 110),
    ("RBAC", "Rollar va ruxsatlar", 120),
]

# Amallar (core-service `action_catalog` analogi)
ACTIONS = [
    ("VIEW", "Ko'rish"),
    ("CREATE", "Yaratish"),
    ("EDIT", "Tahrirlash"),
    ("DELETE", "O'chirish"),
    ("EXPORT", "Eksport"),
]

_ALL = ["VIEW", "CREATE", "EDIT", "DELETE"]

# Har modul uchun mavjud permission juftliklari
MODULE_ACTIONS = {
    "MODERATION": _ALL,
    "CATALOGS": _ALL,
    "USERS": _ALL + ["EXPORT"],
    "EMPLOYEES": _ALL,
    "REPORTS": ["VIEW", "EXPORT"],
    "BILLING": _ALL,
    "INTEGRATIONS": _ALL,
    "TICKETS": _ALL,
    "AUDIT": ["VIEW"],
    "NOTIFICATIONS": _ALL,
    "SETTINGS": ["VIEW", "EDIT"],
    "RBAC": ["VIEW", "EDIT"],
}

# User.role -> default grantlar. FAQAT "admin" uchun — u panel egasi sifatida
# hamma modulni oladi. Oddiy xodim ("staff") default hech narsa olmaydi:
# unga modul-rollar (rbac_user_role) UI orqali biriktiriladi va har bir
# permission individual boshqariladi. superadmin guard'da bypass.
# INTEGRATIONS hech kimga default berilmaydi (faqat superadmin).
ROLE_DEFAULT_GRANTS = {
    "admin": {
        "MODERATION": _ALL,
        "CATALOGS": _ALL,
        "USERS": _ALL + ["EXPORT"],
        "EMPLOYEES": _ALL,
        "REPORTS": ["VIEW", "EXPORT"],
        "BILLING": _ALL,
        "TICKETS": _ALL,
        "AUDIT": ["VIEW"],
        "NOTIFICATIONS": _ALL,
        "SETTINGS": ["VIEW"],
        "RBAC": ["VIEW"],
    },
}

# TZ 4.1.3.2 — web rollari (EmployeeAccountType) va default grantlari.
# seed_rbac hisob turi YARATILGANDA yoki default to'plami BO'SH bo'lganda
# qo'llaydi — admin panelda keyin tahrirlangan to'plamlarni deploy
# overwrite qilmaydi. Grant mapping asosi:
#   moderator   — E4 (e'lon moderatsiyasi) + E5 (e'lon kataloglari)
#   support     — T2 (ticket ko'rib chiqish/eskalatsiya) + A2 (hisobotlar),
#                 tizim jurnallariga faqat o'qish
#   call_center — T3 (murojaat qabul qilish, ticket yaratish), qolgani
#                 faqat ko'rish
ACCOUNT_TYPE_DEFAULTS = [
    # (code, label, description, sort_order, is_protected, grants yoki None)
    ("admin", "Administrator", "Barcha modullarga to'liq kirish", 1, True,
     ROLE_DEFAULT_GRANTS["admin"]),
    ("staff", "Xodim", "Ruxsatlar «Ruxsatlar» oynasida alohida beriladi", 2, True,
     None),
    ("moderator", "Moderator",
     "E'lonlarni tekshirish, tasdiqlash va kataloglarni boshqarish", 3, False,
     {"MODERATION": _ALL, "CATALOGS": _ALL}),
    ("support", "Texnik qo'llab-quvvatlash xodimi",
     "Ticketlarni ko'rib chiqish, eskalatsiya va hisobotlar", 4, False,
     {"TICKETS": ["VIEW", "EDIT"], "REPORTS": ["VIEW", "EXPORT"], "AUDIT": ["VIEW"]}),
    ("call_center", "Call-markaz operatori",
     "Murojaatlarni qabul qilish va ticket yaratish", 5, False,
     {"TICKETS": ["VIEW", "CREATE"], "USERS": ["VIEW"]}),
]

# Xodim hisob turlari. Eski moderator/support/call_center qiymatlari 0101
# migratsiyasida "staff"ga o'tkazilgan; endi TZ 4.1.3.2 bo'yicha alohida
# hisob turlari sifatida qayta seed qilinadi (ACCOUNT_TYPE_DEFAULTS).
STAFF_ROLES = (
    "admin",
    "staff",
    "superadmin",
    "moderator",
    "support",
    "call_center",
)
