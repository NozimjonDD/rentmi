"""
Tests for block / unblock / list endpoints:

  POST   /api/v1/mobile/users/block/
  DELETE /api/v1/mobile/users/block/<user_id>/
  GET    /api/v1/mobile/users/blocked/
"""
import pytest
from rest_framework import status

from apps.moderation.models import UserBlock
from testing.factories import AdminUserFactory, UserFactory

pytestmark = pytest.mark.django_db

BLOCK_URL = "/api/v1/mobile/users/block/"
BLOCKED_URL = "/api/v1/mobile/users/blocked/"


def _unblock_url(user_id: int) -> str:
    return f"{BLOCK_URL}{user_id}/"


# ─── POST /mobile/users/block/ ───────────────────────────────────────────

@pytest.fixture
def block_target():
    return UserFactory()


def _payload(target, user, **overrides):
    data = {
        "blocked_user_id": target.pk,
        "reason": "harassment",
    }
    data.update(overrides)
    return data


# ── Success path ──────────────────────────────────────────────────────

def test_block_user_returns_201(authed_client, auth_user, block_target):
    """Valid block request returns 201."""
    resp = authed_client.post(BLOCK_URL, _payload(block_target, auth_user))
    assert resp.status_code == status.HTTP_201_CREATED


def test_response_contains_required_fields(authed_client, auth_user, block_target):
    """Response must include id, blocked_user, reason, description, created_at."""
    resp = authed_client.post(BLOCK_URL, _payload(block_target, auth_user))
    for field in ("id", "blocked_user", "reason", "description", "created_at"):
        assert field in resp.data


def test_blocked_user_profile_fields(authed_client, auth_user, block_target):
    """blocked_user nested object must have id, first_name, last_name, avatar, phone_number_masked."""
    resp = authed_client.post(BLOCK_URL, _payload(block_target, auth_user))
    bu = resp.data["blocked_user"]
    for field in ("id", "first_name", "last_name", "avatar", "phone_number_masked"):
        assert field in bu


def test_block_creates_db_row(authed_client, auth_user, block_target):
    """A UserBlock row must be persisted."""
    authed_client.post(BLOCK_URL, _payload(block_target, auth_user))
    assert UserBlock.objects.filter(
        blocker=auth_user, blocked_user=block_target, is_deleted=False
    ).exists()


def test_block_reason_optional_defaults_to_other(authed_client, auth_user, block_target):
    """reason field is optional; defaults to 'other'."""
    payload = {"blocked_user_id": block_target.pk}
    resp = authed_client.post(BLOCK_URL, payload)
    assert resp.status_code == status.HTTP_201_CREATED
    block = UserBlock.objects.get(blocker=auth_user, blocked_user=block_target)
    assert block.reason == "other"


# ── Self-block 400 ────────────────────────────────────────────────────

def test_cannot_block_self_returns_400(authed_client, auth_user):
    """Attempting to block yourself returns 400 with code cannot_block_self."""
    resp = authed_client.post(BLOCK_URL, {"blocked_user_id": auth_user.pk})
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert resp.data.get("code") == "cannot_block_self"


# ── Already blocked 409 ───────────────────────────────────────────────

def test_duplicate_block_returns_409(authed_client, auth_user, block_target):
    """Blocking the same user twice returns 409 with code already_blocked."""
    authed_client.post(BLOCK_URL, _payload(block_target, auth_user))
    resp = authed_client.post(BLOCK_URL, _payload(block_target, auth_user))
    assert resp.status_code == status.HTTP_409_CONFLICT
    assert resp.data.get("code") == "already_blocked"


# ── Cannot block admin 403 ────────────────────────────────────────────

def test_cannot_block_admin_returns_403(authed_client):
    """Attempting to block a staff user returns 403 with code cannot_block_admin."""
    admin = AdminUserFactory()
    resp = authed_client.post(BLOCK_URL, {"blocked_user_id": admin.pk, "reason": "spam"})
    assert resp.status_code == status.HTTP_403_FORBIDDEN
    assert resp.data.get("code") == "cannot_block_admin"


# ── Authentication ────────────────────────────────────────────────────

def test_block_unauthenticated_returns_401_or_403(authed_client, auth_user, block_target):
    """Unauthenticated request must be rejected."""
    authed_client.credentials()
    resp = authed_client.post(BLOCK_URL, _payload(block_target, auth_user))
    assert resp.status_code in [
        status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN,
    ]


# ─── DELETE /mobile/users/block/<user_id>/ ───────────────────────────────

@pytest.fixture
def unblock_setup(auth_user):
    target = UserFactory()
    block = UserBlock.objects.create(
        blocker=auth_user,
        blocked_user=target,
        reason="spam",
    )
    return target, block


def test_unblock_returns_204(authed_client, unblock_setup):
    """Valid unblock request returns 204 No Content."""
    target, _ = unblock_setup
    resp = authed_client.delete(_unblock_url(target.pk))
    assert resp.status_code == status.HTTP_204_NO_CONTENT


def test_unblock_soft_deletes_block_row(authed_client, unblock_setup):
    """After DELETE, the UserBlock row must be soft-deleted (is_deleted=True)."""
    target, block = unblock_setup
    authed_client.delete(_unblock_url(target.pk))
    block.refresh_from_db()
    assert block.is_deleted
    assert block.deleted_at is not None


def test_unblock_nonexistent_returns_404(authed_client, unblock_setup):
    """Unblocking a user that was never blocked returns 404."""
    other = UserFactory()
    resp = authed_client.delete(_unblock_url(other.pk))
    assert resp.status_code == status.HTTP_404_NOT_FOUND


def test_can_reblock_after_unblock(authed_client, unblock_setup):
    """After unblocking, the same user can be blocked again (no duplicate constraint)."""
    target, _ = unblock_setup
    authed_client.delete(_unblock_url(target.pk))
    resp = authed_client.post(
        BLOCK_URL,
        {"blocked_user_id": target.pk, "reason": "other"},
    )
    assert resp.status_code == status.HTTP_201_CREATED


def test_unblock_unauthenticated_returns_401_or_403(authed_client, unblock_setup):
    """Unauthenticated request must be rejected."""
    target, _ = unblock_setup
    authed_client.credentials()
    resp = authed_client.delete(_unblock_url(target.pk))
    assert resp.status_code in [
        status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN,
    ]


# ─── GET /mobile/users/blocked/ ──────────────────────────────────────────

@pytest.fixture
def blocked_list_setup(auth_user):
    u1 = UserFactory(first_name="Alice", last_name="Smith")
    u2 = UserFactory(first_name="Bob", last_name="Jones")
    UserBlock.objects.create(blocker=auth_user, blocked_user=u1, reason="spam")
    UserBlock.objects.create(blocker=auth_user, blocked_user=u2, reason="other")
    return u1, u2


def test_blocked_list_returns_200(authed_client, blocked_list_setup):
    """GET returns 200."""
    resp = authed_client.get(BLOCKED_URL)
    assert resp.status_code == status.HTTP_200_OK


def test_response_is_paginated(authed_client, blocked_list_setup):
    """Response must include pagination envelope keys."""
    resp = authed_client.get(BLOCKED_URL)
    for key in ("count", "results"):
        assert key in resp.data


def test_returns_both_blocked_users(authed_client, blocked_list_setup):
    """Both blocked users appear in the results."""
    resp = authed_client.get(BLOCKED_URL)
    assert resp.data["count"] == 2


def test_result_item_has_required_fields(authed_client, blocked_list_setup):
    """Each result item must have id, blocked_user, reason, description, created_at."""
    resp = authed_client.get(BLOCKED_URL)
    item = resp.data["results"][0]
    for field in ("id", "blocked_user", "reason", "description", "created_at"):
        assert field in item


def test_does_not_return_other_users_blocks(authed_client, blocked_list_setup):
    """A user should only see their own blocked list."""
    other = UserFactory()
    third = UserFactory()
    UserBlock.objects.create(blocker=other, blocked_user=third, reason="spam")
    resp = authed_client.get(BLOCKED_URL)
    blocked_ids = [item["blocked_user"]["id"] for item in resp.data["results"]]
    assert third.pk not in blocked_ids


def test_soft_deleted_blocks_excluded(authed_client, auth_user, blocked_list_setup):
    """Soft-deleted blocks must not appear in the list."""
    u1, _ = blocked_list_setup
    block = UserBlock.objects.filter(blocker=auth_user, blocked_user=u1).first()
    block.soft_delete()
    resp = authed_client.get(BLOCKED_URL)
    ids = [item["blocked_user"]["id"] for item in resp.data["results"]]
    assert u1.pk not in ids


def test_search_by_first_name(authed_client, blocked_list_setup):
    """?search=Alice should return only the matching blocked user."""
    resp = authed_client.get(BLOCKED_URL, {"search": "Alice"})
    assert resp.status_code == status.HTTP_200_OK
    names = [item["blocked_user"]["first_name"] for item in resp.data["results"]]
    assert "Alice" in names
    assert "Bob" not in names


def test_search_by_last_name(authed_client, blocked_list_setup):
    """?search=Jones should return only the matching blocked user."""
    resp = authed_client.get(BLOCKED_URL, {"search": "Jones"})
    names = [item["blocked_user"]["first_name"] for item in resp.data["results"]]
    assert "Bob" in names
    assert "Alice" not in names


def test_search_case_insensitive(authed_client, blocked_list_setup):
    """Search is case-insensitive."""
    resp = authed_client.get(BLOCKED_URL, {"search": "alice"})
    names = [item["blocked_user"]["first_name"] for item in resp.data["results"]]
    assert "Alice" in names


def test_pagination_page_size(authed_client, blocked_list_setup):
    """?page_size=1 limits the response to one item per page."""
    resp = authed_client.get(BLOCKED_URL, {"page_size": "1"})
    assert len(resp.data["results"]) == 1
    assert resp.data["count"] == 2


def test_blocked_list_unauthenticated_returns_401_or_403(authed_client, blocked_list_setup):
    """Unauthenticated request must be rejected."""
    authed_client.credentials()
    resp = authed_client.get(BLOCKED_URL)
    assert resp.status_code in [
        status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN,
    ]
