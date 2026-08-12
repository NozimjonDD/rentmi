"""
Central block helpers used by every view, consumer, and signal that
must enforce UserBlock relationships.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db.models import Q

from apps.moderation.models import UserBlock

User = get_user_model()


def get_invisible_user_ids(user) -> set[int]:
    """
    Return user IDs whose content must be hidden for ``user``.

    Symmetric: includes both users whom ``user`` has blocked and users
    who have blocked ``user``.

    Returns an empty set for anonymous/unauthenticated users.
    """
    if not getattr(user, "is_authenticated", False):
        return set()

    blocked_by_me = UserBlock.objects.filter(
        blocker=user, is_deleted=False
    ).values_list("blocked_user_id", flat=True)

    blockers_of_me = UserBlock.objects.filter(
        blocked_user=user, is_deleted=False
    ).values_list("blocker_id", flat=True)

    return set(blocked_by_me) | set(blockers_of_me)


def is_mutually_blocked(user_a, user_b) -> bool:
    """
    Return True if an active UserBlock exists in either direction between
    the two users.  Used for mutual-interaction enforcement (chat
    messages, rental requests, reactions).
    """
    if user_a is None or user_b is None:
        return False
    if getattr(user_a, "pk", None) == getattr(user_b, "pk", None):
        return False
    return UserBlock.objects.filter(
        Q(blocker=user_a, blocked_user=user_b)
        | Q(blocker=user_b, blocked_user=user_a),
        is_deleted=False,
    ).exists()


def has_active_contract_between(user_a, user_b) -> bool:
    """
    Return True if an active PropertyContract exists between the two
    users in either tenant/homeowner direction.

    Active status = ContractStatusChoices.APPROVED (sole active value in
    current schema).
    """
    from apps.common.choices import ContractStatusChoices
    from apps.property.models import PropertyContract

    if user_a is None or user_b is None:
        return False
    return PropertyContract.objects.filter(
        Q(tenant=user_a, homeowner=user_b) | Q(tenant=user_b, homeowner=user_a),
        status=ContractStatusChoices.APPROVED,
        is_deleted=False,
    ).exists()


def filter_announcements_for(queryset, user):
    """Exclude announcements whose owner is invisible to ``user``."""
    invisible = get_invisible_user_ids(user)
    if invisible:
        return queryset.exclude(user_id__in=invisible)
    return queryset


def filter_users_for(queryset, user):
    """Exclude User rows that are invisible to ``user``."""
    invisible = get_invisible_user_ids(user)
    if invisible:
        return queryset.exclude(pk__in=invisible)
    return queryset
