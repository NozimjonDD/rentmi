"""
Tests for POST /api/v1/mobile/moderation/report/
"""
import pytest
from rest_framework import status

from apps.moderation.models import ContentReport, ReportReason
from tests.factories import UserFactory


pytestmark = pytest.mark.django_db


URL = "/api/v1/mobile/moderation/report/"


def _make_active_reason(code: str = "spam_duplicate", **kwargs) -> ReportReason:
    defaults = dict(
        category="spam",
        label="Test reason",
        description_json={},
        applies_to_announcement=True,
        applies_to_user=True,
        applies_to_message=True,
        applies_to_review=True,
        display_order=10,
        is_active=True,
    )
    defaults.update(kwargs)
    return ReportReason.objects.create(code=code, **defaults)


@pytest.fixture
def report_setup(auth_user):
    """Provide a primed reason + target user, isolated from any seeded data."""
    from types import SimpleNamespace
    ReportReason.objects.all().delete()
    return SimpleNamespace(
        reason=_make_active_reason(),
        target_user=UserFactory(),
        reporter=auth_user,
    )


def _payload(report_setup, **overrides):
    data = {
        "content_type": "user",
        "object_id": report_setup.target_user.pk,
        "reason_code": report_setup.reason.code,
        "description": "Optional notes",
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------------------
# Success path
# ---------------------------------------------------------------------------


def test_submit_report_returns_201(authed_client, report_setup):
    resp = authed_client.post(URL, _payload(report_setup))
    assert resp.status_code == status.HTTP_201_CREATED


def test_response_contains_required_fields(authed_client, report_setup):
    resp = authed_client.post(URL, _payload(report_setup))
    assert resp.status_code == status.HTTP_201_CREATED
    for field in ("id", "status", "reason", "created_at", "sla_deadline"):
        assert field in resp.data, f"Missing field: {field}"


def test_reason_nested_object_in_response(authed_client, report_setup):
    resp = authed_client.post(URL, _payload(report_setup))
    reason_data = resp.data["reason"]
    for field in ("code", "category", "label", "display_order"):
        assert field in reason_data


def test_status_is_pending_on_creation(authed_client, report_setup):
    resp = authed_client.post(URL, _payload(report_setup))
    assert resp.data["status"] == "pending"


def test_sla_deadline_set_24h_from_now(authed_client, report_setup):
    resp = authed_client.post(URL, _payload(report_setup))
    assert resp.data["sla_deadline"] is not None
    report = ContentReport.objects.get(pk=resp.data["id"])
    delta = report.sla_deadline - report.created_at
    assert abs(delta.total_seconds() - 24 * 3600) < 60


def test_description_optional(authed_client, report_setup):
    payload = _payload(report_setup)
    payload.pop("description")
    resp = authed_client.post(URL, payload)
    assert resp.status_code == status.HTTP_201_CREATED


# ---------------------------------------------------------------------------
# Duplicate 409
# ---------------------------------------------------------------------------


def test_duplicate_report_returns_409(authed_client, report_setup):
    authed_client.post(URL, _payload(report_setup))
    resp = authed_client.post(URL, _payload(report_setup))
    assert resp.status_code == status.HTTP_409_CONFLICT
    assert resp.data.get("code") == "duplicate_report"


def test_different_user_can_report_same_content(authed_client, authenticate_as, report_setup):
    authed_client.post(URL, _payload(report_setup))
    other_user = UserFactory()
    authenticate_as(other_user)
    resp = authed_client.post(URL, _payload(report_setup))
    assert resp.status_code == status.HTTP_201_CREATED


# ---------------------------------------------------------------------------
# Invalid content_type 400
# ---------------------------------------------------------------------------


def test_invalid_content_type_returns_400(authed_client, report_setup):
    resp = authed_client.post(URL, _payload(report_setup, content_type="spaceship"))
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


# ---------------------------------------------------------------------------
# Content not found 404
# ---------------------------------------------------------------------------


def test_nonexistent_object_id_returns_404(authed_client, report_setup):
    resp = authed_client.post(URL, _payload(report_setup, object_id=999999999))
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.data.get("code") == "content_not_found"


# ---------------------------------------------------------------------------
# Inactive reason 400
# ---------------------------------------------------------------------------


def test_inactive_reason_returns_400(authed_client, report_setup):
    inactive = _make_active_reason(
        code="inactive_reason",
        applies_to_user=True,
        is_active=False,
    )
    resp = authed_client.post(URL, _payload(report_setup, reason_code=inactive.code))
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


# ---------------------------------------------------------------------------
# Inapplicable reason 400
# ---------------------------------------------------------------------------


def test_reason_not_applicable_to_content_type_returns_400(authed_client, report_setup):
    announcement_only = _make_active_reason(
        code="ann_only",
        applies_to_announcement=True,
        applies_to_user=False,
        applies_to_message=False,
        applies_to_review=False,
    )
    resp = authed_client.post(
        URL,
        _payload(
            report_setup,
            content_type="user",
            reason_code=announcement_only.code,
        ),
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


def test_unauthenticated_returns_401_or_403(api_client, report_setup):
    resp = api_client.post(URL, _payload(report_setup))
    assert resp.status_code in (
        status.HTTP_401_UNAUTHORIZED,
        status.HTTP_403_FORBIDDEN,
    )


# ---------------------------------------------------------------------------
# ContentReport row created
# ---------------------------------------------------------------------------


def test_content_report_row_created_in_db(authed_client, report_setup):
    assert ContentReport.objects.count() == 0
    authed_client.post(URL, _payload(report_setup))
    assert ContentReport.objects.count() == 1
    report = ContentReport.objects.first()
    assert report.reporter_id == report_setup.reporter.pk
    assert report.reason_id == report_setup.reason.pk
