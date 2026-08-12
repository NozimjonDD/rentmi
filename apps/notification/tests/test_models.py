from unittest.mock import patch

import pytest
from django.db import IntegrityError

from tests.factories import (
    NotificationTypeFactory, NotificationTemplateFactory,
    NotificationFactory, UserNotificationFactory, UserFactory,
)
from apps.notification.models import (
    Notification, UserNotification,
)


pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# NotificationType
# ---------------------------------------------------------------------------


def test_notification_type_unique_type():
    NotificationTypeFactory(type="INFORMATIONAL")
    with pytest.raises(IntegrityError):
        NotificationTypeFactory(type="INFORMATIONAL")


def test_notification_type_str():
    nt = NotificationTypeFactory()
    assert len(str(nt)) > 0


# ---------------------------------------------------------------------------
# NotificationTemplate
# ---------------------------------------------------------------------------


def test_notification_template_create():
    tpl = NotificationTemplateFactory()
    assert tpl.title is not None
    assert tpl.body is not None


def test_notification_template_type_stored():
    tpl = NotificationTemplateFactory()
    assert tpl.type is not None


# ---------------------------------------------------------------------------
# Notification
# ---------------------------------------------------------------------------


def _make_notification(**kwargs):
    """Create a Notification with a template (required by Notification.save)."""
    if "template" not in kwargs:
        kwargs["template"] = NotificationTemplateFactory(type="NEW_REQUEST")
    return NotificationFactory(**kwargs)


@patch("apps.notification.models.notification_utils.send_push_notification")
def test_notification_create(mock_push):
    notif = _make_notification()
    assert notif.title is not None
    assert not notif.is_sent


@patch("apps.notification.models.notification_utils.send_push_notification")
def test_notification_send_creates_user_notifications(mock_push):
    notif = _make_notification(context={})
    user1 = UserFactory()
    user2 = UserFactory()
    notif.receivers.add(user1, user2)
    notif.send()
    notif.refresh_from_db()
    assert notif.is_sent
    assert UserNotification.objects.filter(notification=notif).count() == 2


@patch("apps.notification.models.notification_utils.send_push_notification")
def test_notification_short_description_truncates(mock_push):
    notif = _make_notification(description="x" * 200)
    assert len(notif.short_description) == 100


@patch("apps.notification.models.notification_utils.send_push_notification")
def test_notification_str(mock_push):
    notif = _make_notification(title="Hello")
    assert "Hello" in str(notif)


@patch("apps.notification.models.notification_utils.send_push_notification")
def test_notification_send_to_all_flag(mock_push):
    notif = _make_notification(send_to_all=True)
    assert notif.send_to_all


# ---------------------------------------------------------------------------
# UserNotification
# ---------------------------------------------------------------------------


@patch("apps.notification.models.notification_utils.send_push_notification")
def test_user_notification_mark_as_read(mock_push):
    un = UserNotificationFactory(notification=_make_notification())
    assert not un.is_read
    un.mark_as_read()
    un.refresh_from_db()
    assert un.is_read
    assert un.read_at is not None


@patch("apps.notification.models.notification_utils.send_push_notification")
def test_user_notification_default_is_read_false(mock_push):
    un = UserNotificationFactory(notification=_make_notification())
    assert not un.is_read


@patch("apps.notification.models.notification_utils.send_push_notification")
def test_user_notification_cascade_from_notification(mock_push):
    un = UserNotificationFactory(notification=_make_notification())
    notif_id = un.notification_id
    Notification.objects.filter(id=notif_id).delete()
    assert not UserNotification.objects.filter(id=un.id).exists()


@patch("apps.notification.models.notification_utils.send_push_notification")
def test_user_notification_str(mock_push):
    un = UserNotificationFactory(notification=_make_notification())
    assert len(str(un)) > 0
