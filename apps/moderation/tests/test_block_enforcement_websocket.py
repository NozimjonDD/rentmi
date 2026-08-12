"""WebSocket block-enforcement tests using channels.testing + Django async tests."""
import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from rest_framework_simplejwt.tokens import RefreshToken

from apps.moderation.models import UserBlock
from project_backend.asgi import application
from testing.factories import (
    ChatRoomFactory,
    HomeownerUserFactory,
    RentalRequestFactory,
    TenantUserFactory,
)


pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.websocket,
    pytest.mark.no_parallel,
]


def _token(user) -> str:
    return str(RefreshToken.for_user(user).access_token)


# ─── WebsocketHandleMessageBlockedTests ──────────────────────────────────

async def test_ws_handle_message_rejects_mutual_block():
    """Uses transaction=True because WebsocketCommunicator opens a real
    channel layer and requires DB commits to be visible across awaits.

    Tenant + Homeowner roles — the WS consumer rejects ORDINARY users
    (see audit finding WS #11)."""
    blocker = await database_sync_to_async(TenantUserFactory)()
    blocked = await database_sync_to_async(HomeownerUserFactory)()

    # Create a rental request between the pair so the message flow can
    # lookup the chat room by request_id.
    request = await database_sync_to_async(RentalRequestFactory)(
        user_id=blocker, sender_id=blocked
    )
    # Establish block AFTER request (otherwise signal auto-rejects it)
    room = await database_sync_to_async(ChatRoomFactory)(
        rental_request=request
    )
    await database_sync_to_async(room.participants.add)(blocker, blocked)
    await database_sync_to_async(UserBlock.objects.create)(
        blocker=blocker, blocked_user=blocked
    )

    token = _token(blocker)
    comm = WebsocketCommunicator(
        application,
        f"/ws/chat/?token={token}&device_id=test-device",
    )
    connected, _ = await comm.connect()
    assert connected

    # Drain welcome frame
    _ = await comm.receive_json_from()

    await comm.send_json_to({
        "type": "message",
        "request_id": request.pk,
        "content": "hi",
        "new_chat": False,
    })
    response = await comm.receive_json_from()
    assert response["type"] == "error"
    assert "chat_blocked" in response["message"]

    await comm.disconnect()


# ─── WebsocketChatRoomListFilterTests ────────────────────────────────────

async def test_ws_chat_room_list_filters_blocked_rooms():
    blocker = await database_sync_to_async(TenantUserFactory)()
    blocked = await database_sync_to_async(HomeownerUserFactory)()
    room = await database_sync_to_async(ChatRoomFactory)()
    await database_sync_to_async(room.participants.add)(blocker, blocked)
    await database_sync_to_async(UserBlock.objects.create)(
        blocker=blocker, blocked_user=blocked
    )

    token = _token(blocker)
    comm = WebsocketCommunicator(
        application, f"/ws/chat/?token={token}&device_id=test"
    )
    connected, _ = await comm.connect()
    assert connected
    _ = await comm.receive_json_from()  # welcome

    await comm.send_json_to({
        "type": "chat_room_list",
        "page": 1,
        "size": 50,
    })
    response = await comm.receive_json_from()
    assert response["type"] == "chat_room_list"
    assert response["count"] == 0

    await comm.disconnect()


# ─── WebsocketBlockOccurredPushTests ─────────────────────────────────────

async def test_ws_block_event_pushed_to_both_users():
    """End-to-end: UserBlock create → signal fires → group_send → consumer
    forwards frame to both users' sockets."""
    u1 = await database_sync_to_async(TenantUserFactory)()
    u2 = await database_sync_to_async(HomeownerUserFactory)()

    comm1 = WebsocketCommunicator(
        application, f"/ws/chat/?token={_token(u1)}&device_id=dev1"
    )
    comm2 = WebsocketCommunicator(
        application, f"/ws/chat/?token={_token(u2)}&device_id=dev2"
    )
    c1_ok, _ = await comm1.connect()
    c2_ok, _ = await comm2.connect()
    assert c1_ok
    assert c2_ok
    _ = await comm1.receive_json_from()  # welcome
    _ = await comm2.receive_json_from()

    # u1 blocks u2 — signal should fire _push_block_event after commit
    await database_sync_to_async(UserBlock.objects.create)(
        blocker=u1, blocked_user=u2
    )

    ev1 = await comm1.receive_json_from(timeout=5)
    ev2 = await comm2.receive_json_from(timeout=5)

    assert ev1["type"] == "block_occurred"
    assert ev1["action"] == "block"
    assert ev1["direction"] == "outgoing"
    assert ev1["other_user_id"] == u2.pk

    assert ev2["type"] == "block_occurred"
    assert ev2["action"] == "block"
    assert ev2["direction"] == "incoming"
    assert ev2["other_user_id"] == u1.pk

    await comm1.disconnect()
    await comm2.disconnect()
