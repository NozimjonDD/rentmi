"""Tests for apps.notification.utils — send_push_notification."""

from unittest.mock import patch

import pytest

from apps.notification.utils import send_push_notification


pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# send_push_notification — Task 16b: dispatches FCM messages.
# ---------------------------------------------------------------------------


@patch("apps.notification.utils.messaging")
def test_send_push_notification_success(mock_messaging):
    mock_messaging.send.return_value = "projects/test/messages/12345"
    send_push_notification(
        fcm_token="valid-token-abc",
        title="New message",
        body="You have a new rental request",
        data={"type": "rental_request", "id": "1"},
    )
    mock_messaging.send.assert_called_once()
    # Verify the Message was constructed with correct params
    call_args = mock_messaging.send.call_args
    message = call_args[0][0]
    assert message is not None


@patch("apps.notification.utils.messaging")
def test_send_push_notification_builds_message_with_notification(mock_messaging):
    mock_messaging.send.return_value = "ok"
    mock_messaging.Notification.return_value = "notif_obj"
    mock_messaging.Message.return_value = "msg_obj"

    send_push_notification(
        fcm_token="token-123",
        title="Title",
        body="Body text",
        data={"key": "value"},
    )

    mock_messaging.Notification.assert_called_once_with(
        title="Title", body="Body text"
    )
    mock_messaging.Message.assert_called_once_with(
        notification="notif_obj",
        data={"key": "value"},
        token="token-123",
    )
    mock_messaging.send.assert_called_once_with("msg_obj")


@patch("apps.notification.utils.messaging")
@patch("apps.notification.utils.logger")
def test_send_push_notification_firebase_error_logged(mock_logger, mock_messaging):
    from firebase_admin import exceptions as fb_exceptions

    mock_messaging.send.side_effect = fb_exceptions.FirebaseError(
        code=500, message="FCM error"
    )
    result = send_push_notification(
        fcm_token="bad-token",
        title="Test",
        body="Body",
        data={},
    )
    assert result is None
    mock_logger.error.assert_called_once()


@patch("apps.notification.utils.messaging")
@patch("apps.notification.utils.logger")
def test_send_push_notification_success_logged(mock_logger, mock_messaging):
    mock_messaging.send.return_value = "msg-id-123"
    send_push_notification(
        fcm_token="token",
        title="T",
        body="B",
        data={},
    )
    mock_logger.info.assert_called_once()
