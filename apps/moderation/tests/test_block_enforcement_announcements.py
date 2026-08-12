"""Tests that announcement list/detail endpoints honour UserBlock."""
from types import SimpleNamespace

import pytest
from rest_framework.test import APIClient

from apps.moderation.models import UserBlock
from testing.factories import (
    PropertyAnnouncementFactory,
    PropertyFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


# ─── GET /api/v1/mobile/announcements/tenant/list/ ───────────────────────

TENANT_LIST_URL = "/api/v1/mobile/announcements/tenant/list/"


def _announcement_ids(resp) -> list[int]:
    return [a["id"] for a in resp.data.get("results", resp.data)]


@pytest.fixture
def tenant_list_setup(auth_user):
    other = UserFactory()
    other_property = PropertyFactory(user=other)
    other_announcement = PropertyAnnouncementFactory(
        user=other,
        property=other_property,
        moderated_status="approved",
        is_deleted=False,
    )
    return SimpleNamespace(
        other=other,
        other_property=other_property,
        other_announcement=other_announcement,
    )


def test_other_announcement_visible_without_block(authed_client, tenant_list_setup):
    resp = authed_client.get(TENANT_LIST_URL)
    assert tenant_list_setup.other_announcement.pk in _announcement_ids(resp)


def test_other_announcement_hidden_when_i_blocked_them(authed_client, auth_user, tenant_list_setup):
    UserBlock.objects.create(blocker=auth_user, blocked_user=tenant_list_setup.other)
    resp = authed_client.get(TENANT_LIST_URL)
    assert tenant_list_setup.other_announcement.pk not in _announcement_ids(resp)


def test_other_announcement_hidden_when_they_blocked_me(authed_client, auth_user, tenant_list_setup):
    UserBlock.objects.create(blocker=tenant_list_setup.other, blocked_user=auth_user)
    resp = authed_client.get(TENANT_LIST_URL)
    assert tenant_list_setup.other_announcement.pk not in _announcement_ids(resp)


def test_soft_deleted_block_restores_visibility(authed_client, auth_user, tenant_list_setup):
    block = UserBlock.objects.create(
        blocker=auth_user, blocked_user=tenant_list_setup.other
    )
    block.soft_delete()
    resp = authed_client.get(TENANT_LIST_URL)
    assert tenant_list_setup.other_announcement.pk in _announcement_ids(resp)


# ─── GET /api/v1/mobile/announcements/reels/list/ ────────────────────────

REELS_LIST_URL = "/api/v1/mobile/announcements/reels/list/"


def _reels_ids(resp) -> list[int]:
    return [a["id"] for a in resp.data.get("results", resp.data)]


@pytest.fixture
def reels_list_setup():
    other = UserFactory()
    other_announcement = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    return SimpleNamespace(other=other, other_announcement=other_announcement)


def test_visible_without_block(authed_client, reels_list_setup):
    resp = authed_client.get(REELS_LIST_URL)
    assert reels_list_setup.other_announcement.pk in _reels_ids(resp)


def test_hidden_when_i_blocked_them(authed_client, auth_user, reels_list_setup):
    UserBlock.objects.create(blocker=auth_user, blocked_user=reels_list_setup.other)
    resp = authed_client.get(REELS_LIST_URL)
    assert reels_list_setup.other_announcement.pk not in _reels_ids(resp)


def test_hidden_when_they_blocked_me(authed_client, auth_user, reels_list_setup):
    UserBlock.objects.create(blocker=reels_list_setup.other, blocked_user=auth_user)
    resp = authed_client.get(REELS_LIST_URL)
    assert reels_list_setup.other_announcement.pk not in _reels_ids(resp)


# ─── Anonymous bypass + popular list filter ──────────────────────────────

POPULAR_URL = "/api/v1/mobile/announcements/tenant/list/"


def test_anonymous_sees_blocked_announcements(authed_client, auth_user):
    """Anonymous users bypass the filter (AllowAny endpoint)."""
    other = UserFactory()
    ann = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    UserBlock.objects.create(blocker=auth_user, blocked_user=other)
    anon = APIClient()  # no auth
    resp = anon.get(POPULAR_URL)
    ids = [a["id"] for a in resp.data.get("results", resp.data)]
    # Without auth, filter bypassed — anonymous sees everything
    assert ann.pk in ids


def test_authenticated_sees_filter_applied(authed_client, auth_user):
    other = UserFactory()
    ann = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    UserBlock.objects.create(blocker=auth_user, blocked_user=other)
    resp = authed_client.get(POPULAR_URL)
    ids = [a["id"] for a in resp.data.get("results", resp.data)]
    assert ann.pk not in ids


# ─── GET /api/v1/mobile/announcements/tenant/home/ ───────────────────────

HOME_URL = "/api/v1/mobile/announcements/tenant/home/"


def _nested_ids(resp) -> list[int]:
    """Walk the category list and collect all nested announcement ids."""
    nested_ids = []
    data = resp.data.get("results", resp.data)
    for category_obj in data:
        # The serializer uses 'announcements' as the field name
        # (TenantAnnouncementsHomeSerializer.get_announcements)
        for key in ("announcements", "property_announcements", "items"):
            items = category_obj.get(key)
            if items is not None:
                nested_ids.extend(
                    a.get("id") for a in items if isinstance(a, dict)
                )
                break
    return nested_ids


def test_blocked_user_announcements_hidden_in_home(authed_client, auth_user):
    from apps.common.models import Category

    # Use order != 1 so the serializer takes the category relation branch
    # (instance.property_announcements.filter(...)) rather than the global
    # popularity queryset, making filtering deterministic.
    category = Category.objects.filter(
        tenant_home=True, is_deleted=False
    ).exclude(order=1).first()
    if category is None:
        category = Category.objects.create(
            title="Test Home Category",
            tenant_home=True,
            order=99,
        )

    other = UserFactory()
    hidden = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
        is_deleted=False,
        category=category,
    )
    visible = PropertyAnnouncementFactory(
        user=auth_user,
        property=PropertyFactory(user=auth_user),
        moderated_status="approved",
        is_deleted=False,
        category=category,
    )

    UserBlock.objects.create(blocker=auth_user, blocked_user=other)
    resp = authed_client.get(HOME_URL)
    assert resp.status_code == 200

    nested_ids = _nested_ids(resp)
    assert hidden.pk not in nested_ids


def test_reverse_block_hides_announcements_in_home(authed_client, auth_user):
    from apps.common.models import Category

    category = Category.objects.filter(
        tenant_home=True, is_deleted=False
    ).exclude(order=1).first()
    if category is None:
        category = Category.objects.create(
            title="Test Home Category Reverse",
            tenant_home=True,
            order=98,
        )

    other = UserFactory()
    hidden = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
        is_deleted=False,
        category=category,
    )

    # other blocks auth_user — auth_user must not see other's announcements
    UserBlock.objects.create(blocker=other, blocked_user=auth_user)
    resp = authed_client.get(HOME_URL)
    assert resp.status_code == 200

    nested_ids = _nested_ids(resp)
    assert hidden.pk not in nested_ids


# ─── GET /api/v1/mobile/announcements/tenant/detail/<pk>/ ────────────────

def _detail_url(ann_id: int) -> str:
    return f"/api/v1/mobile/announcements/tenant/detail/{ann_id}/"


def test_200_without_block(authed_client):
    other = UserFactory()
    ann = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    resp = authed_client.get(_detail_url(ann.pk))
    assert resp.status_code == 200


def test_404_when_i_blocked_owner(authed_client, auth_user):
    other = UserFactory()
    ann = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    UserBlock.objects.create(blocker=auth_user, blocked_user=other)
    resp = authed_client.get(_detail_url(ann.pk))
    assert resp.status_code == 404


def test_404_when_owner_blocked_me(authed_client, auth_user):
    other = UserFactory()
    ann = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    UserBlock.objects.create(blocker=other, blocked_user=auth_user)
    resp = authed_client.get(_detail_url(ann.pk))
    assert resp.status_code == 404


def test_anonymous_can_see_details_despite_block(authed_client, auth_user):
    """AllowAny: anonymous user with no auth bypasses the filter."""
    other = UserFactory()
    ann = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    UserBlock.objects.create(blocker=auth_user, blocked_user=other)
    anon = APIClient()
    resp = anon.get(_detail_url(ann.pk))
    assert resp.status_code == 200


# ─── GET /api/v1/mobile/map/locations/ ───────────────────────────────────

MAP_URL = "/api/v1/mobile/map/locations/"
# Viewport that covers the whole planet — captures all test properties.
MAP_BASE_PARAMS = {
    "zoom": 16,
    "ne_lat": 90,
    "ne_lng": 180,
    "sw_lat": -90,
    "sw_lng": -180,
}


def _property_ids_from_response(data) -> set:
    """Extract Property IDs from the 'properties' list (individual-zoom response)."""
    return {item["id"] for item in data.get("properties", [])}


def test_blocked_users_properties_not_on_map_individual_zoom(authed_client, auth_user):
    """Blocked owner's property must be absent from individual-pin response (zoom 16)."""
    other = UserFactory()
    other_property = PropertyFactory(
        user=other,
        latitude=41.299496,
        longitude=69.240073,
    )
    PropertyAnnouncementFactory(
        user=other,
        property=other_property,
        moderated_status="approved",
    )
    UserBlock.objects.create(blocker=auth_user, blocked_user=other)

    resp = authed_client.get(MAP_URL, MAP_BASE_PARAMS)
    assert resp.status_code == 200
    ids = _property_ids_from_response(resp.data)
    assert other_property.pk not in ids


def test_unblocked_users_properties_visible_on_map(authed_client):
    """Non-blocked owner's property should appear in the individual-pin response."""
    other = UserFactory()
    other_property = PropertyFactory(
        user=other,
        latitude=41.299496,
        longitude=69.240073,
    )
    PropertyAnnouncementFactory(
        user=other,
        property=other_property,
        moderated_status="approved",
    )
    # No block created.

    resp = authed_client.get(MAP_URL, MAP_BASE_PARAMS)
    assert resp.status_code == 200
    ids = _property_ids_from_response(resp.data)
    assert other_property.pk in ids


def test_blocked_users_properties_not_in_cluster_count(authed_client, auth_user):
    """Cluster response (zoom < 16) should not count blocked users' properties."""
    other = UserFactory()
    other_property = PropertyFactory(
        user=other,
        latitude=41.299496,
        longitude=69.240073,
    )
    PropertyAnnouncementFactory(
        user=other,
        property=other_property,
        moderated_status="approved",
    )
    UserBlock.objects.create(blocker=auth_user, blocked_user=other)

    cluster_params = dict(MAP_BASE_PARAMS, zoom=10)
    resp_blocked = authed_client.get(MAP_URL, cluster_params)
    assert resp_blocked.status_code == 200
    total_blocked = resp_blocked.data.get("total_count", 0)

    # Remove the block and re-request to get baseline count.
    UserBlock.objects.filter(blocker=auth_user, blocked_user=other).delete()
    resp_unblocked = authed_client.get(MAP_URL, cluster_params)
    total_unblocked = resp_unblocked.data.get("total_count", 0)

    assert total_blocked < total_unblocked


# ─── GET /api/v1/mobile/wishlist/ ────────────────────────────────────────

WISHLIST_URL = "/api/v1/mobile/wishlist/"


def _add_to_wishlist(user, ann):
    """Add *ann* to *user*'s wishlist via the model directly."""
    from apps.users.models import UserWishlist

    wishlist, _ = UserWishlist.objects.get_or_create(
        user=user,
        defaults={"item_description": "My favorite properties"},
    )
    wishlist.announcement.add(ann)


def _ann_ids_from_response(resp) -> list:
    data = resp.data
    if isinstance(data, dict):
        items = data.get("result", [])
        return [a.get("id") for a in items if isinstance(a, dict)]
    return []


def test_blocked_user_wishlist_items_hidden(authed_client, auth_user):
    other = UserFactory()
    ann = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    _add_to_wishlist(auth_user, ann)

    UserBlock.objects.create(blocker=auth_user, blocked_user=other)
    resp = authed_client.get(WISHLIST_URL)

    assert resp.status_code == 200
    assert ann.pk not in _ann_ids_from_response(resp)


def test_blocker_user_wishlist_items_hidden(authed_client, auth_user):
    """When the announcement owner blocked the viewer, item must also be hidden."""
    other = UserFactory()
    ann = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    _add_to_wishlist(auth_user, ann)

    UserBlock.objects.create(blocker=other, blocked_user=auth_user)
    resp = authed_client.get(WISHLIST_URL)

    assert resp.status_code == 200
    assert ann.pk not in _ann_ids_from_response(resp)


def test_unblocked_wishlist_items_still_visible(authed_client, auth_user):
    other = UserFactory()
    ann = PropertyAnnouncementFactory(
        user=other,
        property=PropertyFactory(user=other),
        moderated_status="approved",
    )
    _add_to_wishlist(auth_user, ann)

    # No block — item must remain visible.
    resp = authed_client.get(WISHLIST_URL)

    assert resp.status_code == 200
    assert ann.pk in _ann_ids_from_response(resp)
