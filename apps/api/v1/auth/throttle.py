from rest_framework.throttling import SimpleRateThrottle
from django.core.cache import cache

FAILED_KEY = "login_failed:{ip}"
# Telefon raqam bo'yicha hisoblagich: yangi OTP so'ralganda ham saqlanadi,
# shuning uchun blokni "qaytadan kod yuborish" bilan aylanib o'tib bo'lmaydi.
PHONE_FAILED_KEY = "otp_failed:{phone}"
MAX_FAILURES = 3
BLOCK_DURATION = 60 * 10  # 10 minutes


def get_client_ip(request):
    # Mijoz o'zi X-Forwarded-For yuborsa blok kaliti almashib ketardi (blokni
    # aylanib o'tish yo'li). Nginx haqiqiy peer IP'ni zanjir oxiriga qo'shadi,
    # shuning uchun oxirgi element olinadi; mijoz qo'shgan qiymatlar oldinda
    # qoladi va kalitga ta'sir qilmaydi.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR")


def record_failed_attempt(ip):
    key = FAILED_KEY.format(ip=ip)
    attempts = cache.get(key, 0) + 1
    cache.set(key, attempts, timeout=BLOCK_DURATION)
    return attempts

def is_ip_blocked(ip):
    key = FAILED_KEY.format(ip=ip)
    return cache.get(key, 0) >= MAX_FAILURES

def clear_failed_attempts(ip):
    cache.delete(FAILED_KEY.format(ip=ip))


def record_phone_failed_attempt(phone):
    key = PHONE_FAILED_KEY.format(phone=phone)
    attempts = cache.get(key, 0) + 1
    cache.set(key, attempts, timeout=BLOCK_DURATION)
    return attempts

def is_phone_blocked(phone):
    key = PHONE_FAILED_KEY.format(phone=phone)
    return cache.get(key, 0) >= MAX_FAILURES

def clear_phone_failed_attempts(phone):
    cache.delete(PHONE_FAILED_KEY.format(phone=phone))