"""Tests for block enforcement in REST chat endpoints."""
from types import SimpleNamespace

import pytest

from apps.common.choices import ContractStatusChoices
from apps.moderation.models import UserBlock
from testing.factories import (
    ChatRoomFactory,
    PropertyContractFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


# ─── GET /api/v1/mobile/chat/list/ ───────────────────────────────────────

CHAT_LIST_URL = "/api/v1/mobile/chat/list/"


def _room_ids(resp) -> list[int]:
    data = resp.data
    if isinstance(data, dict):
        return [r["id"] for r in data.get("results", [])]
    return [r["id"] for r in data]


@pytest.fixture
def chat_list_ctx(auth_user):
    other = UserFactory()

    def _mk_room():
        room = ChatRoomFactory()
        room.participants.add(auth_user, other)
        return room

    return SimpleNamespace(other=other, mk_room=_mk_room)


def test_room_visible_without_block(authed_client, chat_list_ctx):
    room = chat_list_ctx.mk_room()
    resp = authed_client.get(CHAT_LIST_URL)
    assert room.pk in _room_ids(resp)


def test_room_hidden_when_i_blocked_partner_no_contract(authed_client, auth_user, chat_list_ctx):
    room = chat_list_ctx.mk_room()
    UserBlock.objects.create(blocker=auth_user, blocked_user=chat_list_ctx.other)
    resp = authed_client.get(CHAT_LIST_URL)
    assert room.pk not in _room_ids(resp)


def test_room_hidden_when_partner_blocked_me_no_contract(authed_client, auth_user, chat_list_ctx):
    room = chat_list_ctx.mk_room()
    UserBlock.objects.create(blocker=chat_list_ctx.other, blocked_user=auth_user)
    resp = authed_client.get(CHAT_LIST_URL)
    assert room.pk not in _room_ids(resp)


def test_room_visible_when_blocked_but_active_contract(authed_client, auth_user, chat_list_ctx):
    room = chat_list_ctx.mk_room()
    UserBlock.objects.create(blocker=auth_user, blocked_user=chat_list_ctx.other)
    PropertyContractFactory(
        tenant=auth_user,
        homeowner=chat_list_ctx.other,
        status=ContractStatusChoices.APPROVED,
    )
    resp = authed_client.get(CHAT_LIST_URL)
    assert room.pk in _room_ids(resp)


def test_room_visible_when_blocked_but_reverse_direction_contract(authed_client, auth_user, chat_list_ctx):
    """Contract direction (tenant/homeowner) should not matter."""
    room = chat_list_ctx.mk_room()
    UserBlock.objects.create(blocker=auth_user, blocked_user=chat_list_ctx.other)
    PropertyContractFactory(
        tenant=chat_list_ctx.other,   # reversed
        homeowner=auth_user,  # reversed
        status=ContractStatusChoices.APPROVED,
    )
    resp = authed_client.get(CHAT_LIST_URL)
    assert room.pk in _room_ids(resp)


def test_room_hidden_when_contract_not_approved(authed_client, auth_user, chat_list_ctx):
    room = chat_list_ctx.mk_room()
    UserBlock.objects.create(blocker=auth_user, blocked_user=chat_list_ctx.other)
    PropertyContractFactory(
        tenant=auth_user,
        homeowner=chat_list_ctx.other,
        status=ContractStatusChoices.PENDING,
    )
    resp = authed_client.get(CHAT_LIST_URL)
    assert room.pk not in _room_ids(resp)


# ─── GET /api/v1/mobile/chat/<room_id>/messages/ ─────────────────────────

def _messages_url(room_id: int) -> str:
    return f"/api/v1/mobile/chat/{room_id}/messages/"


@pytest.fixture
def chat_messages_ctx(auth_user):
    other = UserFactory()
    room = ChatRoomFactory()
    room.participants.add(auth_user, other)
    return SimpleNamespace(other=other, room=room)


def test_messages_visible_without_block(authed_client, chat_messages_ctx):
    resp = authed_client.get(_messages_url(chat_messages_ctx.room.pk))
    assert resp.status_code == 200


def test_messages_404_when_i_blocked_no_contract(authed_client, auth_user, chat_messages_ctx):
    UserBlock.objects.create(blocker=auth_user, blocked_user=chat_messages_ctx.other)
    resp = authed_client.get(_messages_url(chat_messages_ctx.room.pk))
    assert resp.status_code == 404


def test_messages_404_when_they_blocked_no_contract(authed_client, auth_user, chat_messages_ctx):
    UserBlock.objects.create(blocker=chat_messages_ctx.other, blocked_user=auth_user)
    resp = authed_client.get(_messages_url(chat_messages_ctx.room.pk))
    assert resp.status_code == 404


def test_messages_visible_when_blocked_with_active_contract(authed_client, auth_user, chat_messages_ctx):
    UserBlock.objects.create(blocker=auth_user, blocked_user=chat_messages_ctx.other)
    PropertyContractFactory(
        tenant=auth_user,
        homeowner=chat_messages_ctx.other,
        status=ContractStatusChoices.APPROVED,
    )
    resp = authed_client.get(_messages_url(chat_messages_ctx.room.pk))
    assert resp.status_code == 200


def test_non_participant_gets_404(authed_client, authenticate_as, chat_messages_ctx):
    outsider = UserFactory()
    authenticate_as(outsider)
    resp = authed_client.get(_messages_url(chat_messages_ctx.room.pk))
    assert resp.status_code == 404


def test_nonexistent_room_returns_404(authed_client, chat_messages_ctx):
    resp = authed_client.get(_messages_url(9_999_999))
    assert resp.status_code == 404
