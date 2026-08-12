"""Auth xatolarida HTTP status kodi regression testi.

Tarixiy bug: DEFAULT_AUTHENTICATION_CLASSES'da SessionAuthentication birinchi
turgan — DRF WWW-Authenticate header'ni birinchi authenticator'dan oladi,
SessionAuthentication uni bermagani uchun barcha 401'lar 403'ga aylanib ketgan.
Natijada admin-ui'ning axios interceptor'i (faqat 401'da refresh qiladi) token
eskirganda refresh qilmay, foydalanuvchi 403'da qolib ketgan.
"""
from unittest.mock import patch

from django.test import TestCase


class AuthFailureStatusCodeTest(TestCase):
    """Token yo'q/yaroqsiz bo'lsa 401 qaytishi shart — 403 emas."""

    def setUp(self):
        # To'liq test to'plamida oldingi testdan contextvar orqali user_id
        # oqib o'tib, ActivityLog insert'i FK xatosi beradi (test_permissions.py
        # dagi _NoActivityLogMixin bilan bir xil himoya).
        self._activity_patcher = patch("apps.common.models.ActivityLog.objects.create")
        self._activity_patcher.start()
        self.addCleanup(self._activity_patcher.stop)

    def test_missing_token_returns_401(self):
        resp = self.client.get("/api/v1/admin/rbac/me/")
        self.assertEqual(resp.status_code, 401, resp.content)

    def test_garbage_token_returns_401(self):
        resp = self.client.get(
            "/api/v1/admin/rbac/me/",
            HTTP_AUTHORIZATION="Bearer notavalidtoken",
        )
        self.assertEqual(resp.status_code, 401, resp.content)

    def test_expired_or_invalid_signature_token_returns_401(self):
        # To'g'ri formatdagi, lekin imzosi yaroqsiz JWT — simplejwt uchun
        # eskirgan token bilan bir xil yo'ldan (InvalidToken) o'tadi.
        bogus_jwt = (
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
            "eyJ0b2tlbl90eXBlIjoiYWNjZXNzIiwiZXhwIjoxNjAwMDAwMDAwLCJqdGkiOiJ4IiwidXNlcl9pZCI6MX0."
            "invalidsignature"
        )
        resp = self.client.get(
            "/api/v1/admin/rbac/me/",
            HTTP_AUTHORIZATION=f"Bearer {bogus_jwt}",
        )
        self.assertEqual(resp.status_code, 401, resp.content)
