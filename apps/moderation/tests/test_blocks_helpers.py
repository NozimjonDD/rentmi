"""Unit tests for apps/moderation/blocks.py helpers."""
import pytest
from django.contrib.auth.models import AnonymousUser

from apps.common.choices import ContractStatusChoices
from apps.moderation.blocks import (
    filter_announcements_for,
    filter_users_for,
    get_invisible_user_ids,
    has_active_contract_between,
    is_mutually_blocked,
)
from apps.moderation.models import UserBlock
from apps.property.models import PropertyAnnouncement
from testing.factories import (
    PropertyAnnouncementFactory,
    PropertyContractFactory,
    PropertyFactory,
    UserFactory,
)


pytestmark = pytest.mark.django_db


# ─── get_invisible_user_ids ──────────────────────────────────────────────

@pytest.fixture
def invisible_users():
    return UserFactory(), UserFactory(), UserFactory()


def test_empty_set_when_no_blocks(invisible_users):
    me, _, _ = invisible_users
    assert get_invisible_user_ids(me) == set()


def test_includes_users_i_blocked(invisible_users):
    me, other, _ = invisible_users
    UserBlock.objects.create(blocker=me, blocked_user=other)
    assert get_invisible_user_ids(me) == {other.pk}


def test_includes_users_who_blocked_me(invisible_users):
    me, other, _ = invisible_users
    UserBlock.objects.create(blocker=other, blocked_user=me)
    assert get_invisible_user_ids(me) == {other.pk}


def test_union_of_both_directions(invisible_users):
    me, other, stranger = invisible_users
    UserBlock.objects.create(blocker=me, blocked_user=other)
    UserBlock.objects.create(blocker=stranger, blocked_user=me)
    assert get_invisible_user_ids(me) == {other.pk, stranger.pk}


def test_soft_deleted_blocks_ignored(invisible_users):
    me, other, _ = invisible_users
    block = UserBlock.objects.create(blocker=me, blocked_user=other)
    block.soft_delete()
    assert get_invisible_user_ids(me) == set()


def test_anonymous_user_returns_empty():
    assert get_invisible_user_ids(AnonymousUser()) == set()


def test_none_user_returns_empty():
    assert get_invisible_user_ids(None) == set()


# ─── is_mutually_blocked ─────────────────────────────────────────────────

@pytest.fixture
def ab_users():
    return UserFactory(), UserFactory()


def test_false_when_no_blocks(ab_users):
    user_a, user_b = ab_users
    assert not is_mutually_blocked(user_a, user_b)


def test_true_when_a_blocked_b(ab_users):
    user_a, user_b = ab_users
    UserBlock.objects.create(blocker=user_a, blocked_user=user_b)
    assert is_mutually_blocked(user_a, user_b)


def test_true_when_b_blocked_a(ab_users):
    user_a, user_b = ab_users
    UserBlock.objects.create(blocker=user_b, blocked_user=user_a)
    assert is_mutually_blocked(user_a, user_b)


def test_false_when_block_soft_deleted(ab_users):
    user_a, user_b = ab_users
    block = UserBlock.objects.create(
        blocker=user_a, blocked_user=user_b
    )
    block.soft_delete()
    assert not is_mutually_blocked(user_a, user_b)


def test_false_for_self(ab_users):
    user_a, _ = ab_users
    assert not is_mutually_blocked(user_a, user_a)


def test_false_for_self_different_instances(ab_users):
    """Guard must trigger on pk equality, not Python object identity."""
    user_a, _ = ab_users
    from django.contrib.auth import get_user_model
    User = get_user_model()
    user_a_refetched = User.objects.get(pk=user_a.pk)
    assert user_a is not user_a_refetched  # distinct instances
    assert not is_mutually_blocked(user_a, user_a_refetched)


def test_false_when_either_is_none(ab_users):
    user_a, user_b = ab_users
    assert not is_mutually_blocked(user_a, None)
    assert not is_mutually_blocked(None, user_b)


# ─── has_active_contract_between ─────────────────────────────────────────

@pytest.fixture
def contract_users():
    return UserFactory(), UserFactory()


def test_false_without_contract(contract_users):
    tenant, homeowner = contract_users
    assert not has_active_contract_between(tenant, homeowner)


def test_true_for_approved_contract(contract_users):
    tenant, homeowner = contract_users
    PropertyContractFactory(
        tenant=tenant,
        homeowner=homeowner,
        status=ContractStatusChoices.APPROVED,
    )
    assert has_active_contract_between(tenant, homeowner)
    # Works in either direction order
    assert has_active_contract_between(homeowner, tenant)


def test_false_for_pending_contract(contract_users):
    tenant, homeowner = contract_users
    PropertyContractFactory(
        tenant=tenant,
        homeowner=homeowner,
        status=ContractStatusChoices.PENDING,
    )
    assert not has_active_contract_between(tenant, homeowner)


def test_false_for_rejected_contract(contract_users):
    tenant, homeowner = contract_users
    PropertyContractFactory(
        tenant=tenant,
        homeowner=homeowner,
        status=ContractStatusChoices.REJECTED,
    )
    assert not has_active_contract_between(tenant, homeowner)


def test_false_for_soft_deleted_contract(contract_users):
    tenant, homeowner = contract_users
    contract = PropertyContractFactory(
        tenant=tenant,
        homeowner=homeowner,
        status=ContractStatusChoices.APPROVED,
    )
    contract.soft_delete()
    assert not has_active_contract_between(tenant, homeowner)


# ─── filter_announcements_for ────────────────────────────────────────────

@pytest.fixture
def announcement_setup():
    me = UserFactory()
    other = UserFactory()
    other_announcement = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
    )
    my_announcement = PropertyAnnouncementFactory(
        user=me,
        property=PropertyFactory(user=me),
    )
    return me, other, other_announcement, my_announcement


def test_excludes_announcements_owned_by_blocked_user(announcement_setup):
    me, other, other_announcement, my_announcement = announcement_setup
    UserBlock.objects.create(blocker=me, blocked_user=other)
    ids = set(
        filter_announcements_for(
            PropertyAnnouncement.objects.all(), me
        ).values_list("pk", flat=True)
    )
    assert my_announcement.pk in ids
    assert other_announcement.pk not in ids


def test_excludes_announcements_when_blocker_blocked_me(announcement_setup):
    me, other, other_announcement, _ = announcement_setup
    UserBlock.objects.create(blocker=other, blocked_user=me)
    ids = set(
        filter_announcements_for(
            PropertyAnnouncement.objects.all(), me
        ).values_list("pk", flat=True)
    )
    assert other_announcement.pk not in ids


def test_returns_queryset_unchanged_when_no_blocks(announcement_setup):
    me, _, other_announcement, my_announcement = announcement_setup
    ids = set(
        filter_announcements_for(
            PropertyAnnouncement.objects.all(), me
        ).values_list("pk", flat=True)
    )
    assert my_announcement.pk in ids
    assert other_announcement.pk in ids


def test_anonymous_user_gets_queryset_unchanged(announcement_setup):
    me, other, other_announcement, _ = announcement_setup
    UserBlock.objects.create(blocker=me, blocked_user=other)
    anon = AnonymousUser()
    ids = set(
        filter_announcements_for(
            PropertyAnnouncement.objects.all(), anon
        ).values_list("pk", flat=True)
    )
    # Anonymous sees both — no filter applied
    assert other_announcement.pk in ids


# ─── filter_users_for ────────────────────────────────────────────────────

@pytest.fixture
def filter_users_setup():
    return UserFactory(), UserFactory(), UserFactory()


def test_excludes_invisible_users(filter_users_setup):
    me, other, stranger = filter_users_setup
    UserBlock.objects.create(blocker=me, blocked_user=other)
    User = type(me)
    ids = set(
        filter_users_for(User.objects.all(), me).values_list(
            "pk", flat=True
        )
    )
    assert other.pk not in ids
    assert stranger.pk in ids
    assert me.pk in ids


def test_filter_users_returns_queryset_unchanged_when_no_blocks(filter_users_setup):
    me, other, stranger = filter_users_setup
    User = type(me)
    ids = set(
        filter_users_for(User.objects.all(), me).values_list(
            "pk", flat=True
        )
    )
    assert other.pk in ids
    assert stranger.pk in ids
