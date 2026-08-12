import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import Count
from firebase_admin import messaging
from firebase_admin import exceptions

logger = logging.getLogger(__name__)


def send_push_notification(fcm_token, title, body, data):
    message = messaging.Message(
        notification=messaging.Notification(
            title=title,
            body=body,
        ),
        data=data,
        token=fcm_token,
    )

    try:
        response = messaging.send(message)
    except exceptions.FirebaseError as e:
        logger.error("FCM send failed for token %s: %s", fcm_token[:20], e)
        return

    logger.info("FCM message sent: %s", response)


def push_unread_count(user_ids):
    """O'qilmagan notification sonini foydalanuvchining WS guruhiga yuboradi.

    Atomic blok ichidan chaqirilsa commitdan keyin ishga tushadi — aks holda
    WS process hali yozilmagan ma'lumotni sanab, eski sonni yuboradi.
    """
    user_ids = list({user_id for user_id in user_ids if user_id})
    if not user_ids:
        return

    transaction.on_commit(lambda: _push_unread_count(user_ids))


def _push_unread_count(user_ids):
    from .models import UserNotification

    layer = get_channel_layer()
    if layer is None:
        logger.warning("channel_layer not configured; skipping unread count push")
        return

    try:
        counts = dict(
            UserNotification.objects.filter(
                user_id__in=user_ids,
                is_read=False,
                is_deleted=False,
            ).values('user_id').annotate(cnt=Count('id')).values_list('user_id', 'cnt')
        )

        for user_id in user_ids:
            async_to_sync(layer.group_send)(
                f"user_{user_id}",
                {
                    "type": "notification_unread_update",
                    "count": counts.get(user_id, 0),
                }
            )
    except Exception:
        logger.exception("Failed to push unread notification count for users=%s", user_ids)


def send_push_notification_bulk(messages):
    try:
        response = messaging.send_each(messages)
    except exceptions.FirebaseError as e:
        logger.error("FCM bulk send failed: %s", e)
        return

    logger.info("FCM bulk sent: %d success, %d failure", response.success_count, response.failure_count)
