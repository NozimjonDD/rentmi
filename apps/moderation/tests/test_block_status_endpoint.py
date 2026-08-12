"""Tests for GET /api/v1/mobile/users/<id>/block-status/."""
import pytest

from apps.moderation.models import UserBlock
from testing.factories import UserFactory


pytestmark = pytest.mark.django_db


def _url(user_id: int) -> str:
    return f"/api/v1/mobile/users/{user_id}/block-status/"


@pytest.fixture
def other_user():
    return UserFactory()


def test_returns_all_flags_false_when_no_relationship(authed_client, other_user):
    resp = authed_client.get(_url(other_user.pk))
    assert resp.status_code == 200
    assert resp.data["target_user_id"] == other_user.pk
    assert not resp.data["is_blocked_by_me"]
    assert not resp.data["has_blocked_me"]
    assert resp.data["can_interact"]
    assert not resp.data["has_active_contract"]


def test_reflects_my_block(authed_client, auth_user, other_user):
    UserBlock.objects.create(blocker=auth_user, blocked_user=other_user)
    resp = authed_client.get(_url(other_user.pk))
    assert resp.status_code == 200
    assert resp.data["is_blocked_by_me"]
    assert not resp.data["has_blocked_me"]
    assert not resp.data["can_interact"]


def test_reflects_their_block(authed_client, auth_user, other_user):
    UserBlock.objects.create(blocker=other_user, blocked_user=auth_user)
    resp = authed_client.get(_url(other_user.pk))
    assert resp.status_code == 200
    assert not resp.data["is_blocked_by_me"]
    assert resp.data["has_blocked_me"]
    assert not resp.data["can_interact"]


def test_reflects_mutual_block(authed_client, auth_user, other_user):
    UserBlock.objects.create(blocker=auth_user, blocked_user=other_user)
    UserBlock.objects.create(blocker=other_user, blocked_user=auth_user)
    resp = authed_client.get(_url(other_user.pk))
    assert resp.data["is_blocked_by_me"]
    assert resp.data["has_blocked_me"]
    assert not resp.data["can_interact"]


def test_soft_deleted_block_treated_as_absent(authed_client, auth_user, other_user):
    block = UserBlock.objects.create(
        blocker=auth_user, blocked_user=other_user
    )
    block.soft_delete()
    resp = authed_client.get(_url(other_user.pk))
    assert not resp.data["is_blocked_by_me"]
    assert resp.data["can_interact"]


def test_reflects_active_contract_flag(authed_client, auth_user, other_user):
    from apps.common.choices import ContractStatusChoices
    from testing.factories import PropertyContractFactory
    PropertyContractFactory(
        tenant=auth_user,
        homeowner=other_user,
        status=ContractStatusChoices.APPROVED,
    )
    resp = authed_client.get(_url(other_user.pk))
    assert resp.data["has_active_contract"]


def test_self_returns_404(authed_client, auth_user):
    resp = authed_client.get(_url(auth_user.pk))
    assert resp.status_code == 404
    assert resp.data.get("code") == "user_not_found"


def test_nonexistent_user_returns_404(authed_client):
    resp = authed_client.get(_url(9_999_999))
    assert resp.status_code == 404


def test_soft_deleted_user_returns_404(authed_client, other_user):
    from apps.users.models import User  # noqa: F401
    # Soft-delete the target (simulate account deletion)
    other_user.soft_delete() if hasattr(other_user, "soft_delete") else (
        setattr(other_user, "is_deleted", True),
        other_user.save(),
    )
    resp = authed_client.get(_url(other_user.pk))
    assert resp.status_code == 404


def test_requires_authentication(authed_client, other_user):
    authed_client.credentials()  # clear auth
    resp = authed_client.get(_url(other_user.pk))
    assert resp.status_code in (401, 403)
