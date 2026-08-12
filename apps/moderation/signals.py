"""
UserBlock lifecycle side-effects.

- On new active block:
    * auto-reject pending rental requests between the pair
    * broadcast block_occurred event to both users' WebSocket groups
- On soft-delete (unblock):
    * broadcast block_occurred event with action="unblock"
"""
from __future__ import annotations

import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import Q
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.common.choices import RentalRequestChoices
from apps.moderation.models import UserBlock

logger = logging.getLogger(__name__)


def _push_block_event(blocker_id: int, blocked_id: int, action: str) -> None:
    """
    Send `block_occurred` to both participants' user-scoped WebSocket groups.

    ``action`` is ``"block"`` or ``"unblock"``.
    """
    layer = get_channel_layer()
    if layer is None:
        logger.warning("channel_layer not configured; skipping block_occurred push")
        return

    payload_outgoing = {
        "type": "block_occurred",
        "action": action,
        "direction": "outgoing",
        "other_user_id": blocked_id,
    }
    payload_incoming = {
        "type": "block_occurred",
        "action": action,
        "direction": "incoming",
        "other_user_id": blocker_id,
    }
    try:
        async_to_sync(layer.group_send)(f"user_{blocker_id}", payload_outgoing)
        async_to_sync(layer.group_send)(f"user_{blocked_id}", payload_incoming)
    except Exception:
        logger.exception(
            "Failed to push block_occurred event for blocker=%s blocked=%s",
            blocker_id, blocked_id,
        )


@receiver(post_save, sender=UserBlock)
def on_userblock_saved(sender, instance, created, **kwargs):
    """
    - Created + not deleted  → fresh block: reject pending requests + push event.
    - Not created + is_deleted → unblock (soft-delete flip): push event only.
    """
    from apps.property.models import RentalRequest

    if created and not instance.is_deleted:
        pair_filter = (
            Q(user_id=instance.blocker_id, sender_id=instance.blocked_user_id)
            | Q(user_id=instance.blocked_user_id, sender_id=instance.blocker_id)
        )
        affected = RentalRequest.objects.filter(
            pair_filter,
            status=RentalRequestChoices.PENDING,
            is_deleted=False,
        ).update(status=RentalRequestChoices.REJECTED)
        if affected:
            logger.info(
                "UserBlock #%s: auto-rejected %s pending rental requests",
                instance.pk, affected,
            )

        blocker_id = instance.blocker_id
        blocked_id = instance.blocked_user_id
        transaction.on_commit(
            lambda: _push_block_event(
                blocker_id=blocker_id,
                blocked_id=blocked_id,
                action="block",
            )
        )
    elif not created and instance.is_deleted:
        blocker_id = instance.blocker_id
        blocked_id = instance.blocked_user_id
        transaction.on_commit(
            lambda: _push_block_event(
                blocker_id=blocker_id,
                blocked_id=blocked_id,
                action="unblock",
            )
        )
