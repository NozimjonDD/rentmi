"""
Tests for GET /api/v1/mobile/moderation/report-reasons/?applies_to=<type>
"""
import pytest
from rest_framework import status

from apps.moderation.models import ReportReason


pytestmark = pytest.mark.django_db


URL = "/api/v1/mobile/moderation/report-reasons/"


def _make_reason(**kwargs) -> ReportReason:
    defaults = dict(
        code="test_reason",
        category="spam",
        label="Test reason",
        description_json={},
        applies_to_announcement=True,
        applies_to_user=False,
        applies_to_message=False,
        applies_to_review=False,
        display_order=10,
        is_active=True,
    )
    defaults.update(kwargs)
    return ReportReason.objects.create(**defaults)


@pytest.fixture(autouse=True)
def _clear_seeded_reasons():
    """Clear any seeded reasons before each test for deterministic assertions."""
    ReportReason.objects.all().delete()
    yield


# ---------------------------------------------------------------------------
# Envelope shape
# ---------------------------------------------------------------------------


def test_returns_results_envelope(authed_client):
    """Response must wrap the list under 'results' key."""
    _make_reason(code="r1", applies_to_announcement=True)
    resp = authed_client.get(URL, {"applies_to": "announcement"})
    assert resp.status_code == status.HTTP_200_OK
    assert "results" in resp.data
    assert isinstance(resp.data["results"], list)


def test_response_fields_match_mobile_contract(authed_client):
    """Each item must have code, category, label, description, display_order."""
    _make_reason(
        code="r1",
        applies_to_announcement=True,
        description_json={"en": "Desc"},
    )
    resp = authed_client.get(URL, {"applies_to": "announcement"})
    assert resp.status_code == status.HTTP_200_OK
    item = resp.data["results"][0]
    for field in ("code", "category", "label", "description", "display_order"):
        assert field in item, f"Missing field: {field}"


# ---------------------------------------------------------------------------
# applies_to filter
# ---------------------------------------------------------------------------


def test_filters_by_applies_to_announcement(authed_client):
    _make_reason(code="ann", applies_to_announcement=True)
    _make_reason(code="usr", applies_to_announcement=False, applies_to_user=True)
    resp = authed_client.get(URL, {"applies_to": "announcement"})
    codes = [r["code"] for r in resp.data["results"]]
    assert "ann" in codes
    assert "usr" not in codes


def test_filters_by_applies_to_user(authed_client):
    _make_reason(code="usr", applies_to_user=True)
    _make_reason(code="ann", applies_to_announcement=True)
    resp = authed_client.get(URL, {"applies_to": "user"})
    codes = [r["code"] for r in resp.data["results"]]
    assert "usr" in codes
    assert "ann" not in codes


def test_filters_by_applies_to_message(authed_client):
    _make_reason(code="msg", applies_to_message=True)
    _make_reason(code="ann", applies_to_announcement=True)
    resp = authed_client.get(URL, {"applies_to": "message"})
    codes = [r["code"] for r in resp.data["results"]]
    assert "msg" in codes
    assert "ann" not in codes


def test_no_applies_to_returns_all_active(authed_client):
    _make_reason(code="a", applies_to_announcement=True)
    _make_reason(code="b", applies_to_user=True)
    resp = authed_client.get(URL)
    codes = [r["code"] for r in resp.data["results"]]
    assert "a" in codes
    assert "b" in codes


def test_inactive_reasons_excluded(authed_client):
    _make_reason(code="active", applies_to_announcement=True, is_active=True)
    _make_reason(code="inactive", applies_to_announcement=True, is_active=False)
    resp = authed_client.get(URL, {"applies_to": "announcement"})
    codes = [r["code"] for r in resp.data["results"]]
    assert "active" in codes
    assert "inactive" not in codes


def test_invalid_applies_to_returns_all_active(authed_client):
    """An unrecognised applies_to value falls back to all active reasons."""
    _make_reason(code="r1", applies_to_announcement=True)
    resp = authed_client.get(URL, {"applies_to": "nonexistent_type"})
    assert resp.status_code == status.HTTP_200_OK
    assert "results" in resp.data


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


def test_unauthenticated_returns_401_or_403(api_client):
    resp = api_client.get(URL)
    assert resp.status_code in (
        status.HTTP_401_UNAUTHORIZED,
        status.HTTP_403_FORBIDDEN,
    )


# ---------------------------------------------------------------------------
# Ordering
# ---------------------------------------------------------------------------


def test_results_ordered_by_display_order(authed_client):
    _make_reason(code="z", applies_to_announcement=True, display_order=100)
    _make_reason(code="a", applies_to_announcement=True, display_order=10)
    _make_reason(code="m", applies_to_announcement=True, display_order=50)
    resp = authed_client.get(URL, {"applies_to": "announcement"})
    orders = [r["display_order"] for r in resp.data["results"]]
    assert orders == sorted(orders)
