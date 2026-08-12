"""Signal behaviour: auto-reject + WS push on UserBlock lifecycle."""
from unittest.mock import MagicMock, patch

import pytest
from django.test import TestCase

from apps.common.choices import RentalRequestChoices
from apps.moderation.models import UserBlock
from testing.factories import (
    RentalRequestFactory,
    UserFactory,
)


pytestmark = pytest.mark.django_db


# ─── AutoRejectPendingOnBlockTests ───────────────────────────────────────
# DB behaviour runs inside the test transaction, no on_commit capture needed.

@pytest.fixture
def block_pair():
    return UserFactory(), UserFactory()


def _mk_request(tenant, owner, status=RentalRequestChoices.PENDING):
    return RentalRequestFactory(
        user_id=tenant, sender_id=owner, status=status
    )


def test_pending_request_tenant_to_owner_auto_rejected(block_pair):
    blocker, blocked = block_pair
    req = _mk_request(blocked, blocker)
    UserBlock.objects.create(blocker=blocker, blocked_user=blocked)
    req.refresh_from_db()
    assert req.status == RentalRequestChoices.REJECTED


def test_pending_request_owner_to_tenant_auto_rejected(block_pair):
    blocker, blocked = block_pair
    req = _mk_request(blocker, blocked)
    UserBlock.objects.create(blocker=blocker, blocked_user=blocked)
    req.refresh_from_db()
    assert req.status == RentalRequestChoices.REJECTED


def test_approved_request_untouched(block_pair):
    blocker, blocked = block_pair
    req = _mk_request(
        blocked, blocker, status=RentalRequestChoices.APPROVED
    )
    UserBlock.objects.create(blocker=blocker, blocked_user=blocked)
    req.refresh_from_db()
    assert req.status == RentalRequestChoices.APPROVED


def test_rejected_request_untouched(block_pair):
    blocker, blocked = block_pair
    req = _mk_request(
        blocked, blocker, status=RentalRequestChoices.REJECTED
    )
    UserBlock.objects.create(blocker=blocker, blocked_user=blocked)
    req.refresh_from_db()
    assert req.status == RentalRequestChoices.REJECTED


def test_unrelated_request_untouched(block_pair):
    blocker, blocked = block_pair
    other = UserFactory()
    req = _mk_request(other, blocker)
    UserBlock.objects.create(blocker=blocker, blocked_user=blocked)
    req.refresh_from_db()
    assert req.status == RentalRequestChoices.PENDING


def test_soft_deleted_request_untouched(block_pair):
    blocker, blocked = block_pair
    req = _mk_request(blocked, blocker)
    req.soft_delete()
    UserBlock.objects.create(blocker=blocker, blocked_user=blocked)
    req.refresh_from_db()
    assert req.status == RentalRequestChoices.PENDING


# ─── BlockEventPushTests ─────────────────────────────────────────────────
# WS push is deferred via transaction.on_commit — use captureOnCommitCallbacks
# (TestCase helper) to execute the callbacks inside the test transaction.

class BlockEventPushTests(TestCase):
    """Uses TestCase to access captureOnCommitCallbacks helper."""

    def setUp(self):
        # To'liq test to'plamida oldingi testdan contextvar orqali user_id oqib
        # o'tib, ActivityLog insert'i teardown'da FK xatosi beradi (rbac
        # testlaridagi _NoActivityLogMixin bilan bir xil himoya).
        activity_patcher = patch("apps.common.models.ActivityLog.objects.create")
        activity_patcher.start()
        self.addCleanup(activity_patcher.stop)

        self.blocker = UserFactory()
        self.blocked = UserFactory()

    @patch("apps.moderation.signals._push_block_event")
    def test_block_creation_schedules_push_after_commit(self, mock_push):
        with self.captureOnCommitCallbacks(execute=True):
            UserBlock.objects.create(
                blocker=self.blocker, blocked_user=self.blocked
            )
        mock_push.assert_called_once_with(
            blocker_id=self.blocker.pk,
            blocked_id=self.blocked.pk,
            action="block",
        )

    @patch("apps.moderation.signals._push_block_event")
    def test_push_not_called_before_commit(self, mock_push):
        # Without execute=True the callbacks are captured but not run
        with self.captureOnCommitCallbacks(execute=False):
            UserBlock.objects.create(
                blocker=self.blocker, blocked_user=self.blocked
            )
            mock_push.assert_not_called()

    @patch("apps.moderation.signals._push_block_event")
    def test_soft_delete_schedules_unblock_push(self, mock_push):
        block = UserBlock.objects.create(
            blocker=self.blocker, blocked_user=self.blocked
        )
        mock_push.reset_mock()
        with self.captureOnCommitCallbacks(execute=True):
            block.soft_delete()
        mock_push.assert_called_once_with(
            blocker_id=self.blocker.pk,
            blocked_id=self.blocked.pk,
            action="unblock",
        )


# ─── PushBlockEventTests ─────────────────────────────────────────────────
# Direct unit tests of the _push_block_event helper — no signal involvement.

@patch("apps.moderation.signals.async_to_sync")
@patch("apps.moderation.signals.get_channel_layer")
def test_push_calls_group_send_twice(mock_get_layer, mock_sync):
    from apps.moderation.signals import _push_block_event
    # MagicMock so `layer.group_send` is a callable attr — a plain
    # `object()` would raise AttributeError before async_to_sync is reached,
    # and the caught `except Exception` would silently swallow it (giving 0).
    mock_get_layer.return_value = MagicMock()

    _push_block_event(blocker_id=1, blocked_id=2, action="block")

    # async_to_sync is called once per group_send invocation → twice total
    assert mock_sync.call_count == 2


@patch("apps.moderation.signals.async_to_sync")
@patch("apps.moderation.signals.get_channel_layer")
def test_push_no_op_when_layer_none(mock_get_layer, mock_sync):
    from apps.moderation.signals import _push_block_event
    mock_get_layer.return_value = None

    _push_block_event(blocker_id=1, blocked_id=2, action="block")

    mock_sync.assert_not_called()


@patch("apps.moderation.signals.async_to_sync")
@patch("apps.moderation.signals.get_channel_layer")
def test_push_swallows_channel_errors(mock_get_layer, mock_sync):
    from apps.moderation.signals import _push_block_event
    mock_get_layer.return_value = object()
    mock_sync.side_effect = RuntimeError("redis down")

    # Must not raise — exception is logged and swallowed
    try:
        _push_block_event(blocker_id=1, blocked_id=2, action="block")
    except RuntimeError:
        pytest.fail("_push_block_event should swallow RuntimeError via try/except")
