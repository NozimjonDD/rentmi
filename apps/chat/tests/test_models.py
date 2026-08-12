import pytest

from apps.chat.models import ChatRoom, Message
from apps.users.models import User
from tests.factories import (
    ChatRoomFactory, MessageFactory, ChatMediaFactory,
    UserFactory,
)


pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# ChatRoom
# ---------------------------------------------------------------------------


def test_chat_type_choices():
    for ct in ["private", "group", "tenant_homeowner"]:
        room = ChatRoomFactory(chat_type=ct)
        assert room.chat_type == ct


def test_m2m_participants():
    room = ChatRoomFactory()
    user1 = UserFactory()
    user2 = UserFactory()
    room.participants.add(user1, user2)
    assert room.participants.count() == 2


def test_str_with_name():
    room = ChatRoomFactory(name="Test Room")
    assert "Test Room" in str(room)


def test_is_active_default():
    room = ChatRoomFactory()
    assert room.is_active


def test_is_archived_default():
    room = ChatRoomFactory()
    assert not room.is_archived


# ---------------------------------------------------------------------------
# Message
# ---------------------------------------------------------------------------


def test_message_type_choices():
    for mt in ["text", "image", "file", "audio", "video", "system"]:
        msg = MessageFactory(message_type=mt)
        assert msg.message_type == mt


def test_message_ordering_by_created_at():
    room = ChatRoomFactory()
    sender = UserFactory()
    MessageFactory(chat_room=room, sender=sender, content="First")
    MessageFactory(chat_room=room, sender=sender, content="Second")
    messages = list(Message.objects.filter(chat_room=room))
    assert messages[0].content == "First"
    assert messages[1].content == "Second"


def test_message_sender_set_null_on_delete():
    sender = UserFactory()
    reader = UserFactory()
    msg = MessageFactory(sender=sender, read_by=reader)
    User.objects.filter(id=sender.id).delete()
    msg.refresh_from_db()
    assert msg.sender is None


def test_message_is_read_default():
    msg = MessageFactory()
    assert not msg.is_read


# ---------------------------------------------------------------------------
# ChatMedia
# ---------------------------------------------------------------------------


def test_chat_media_type_choices():
    media = ChatMediaFactory(type="image")
    assert media.type == "image"


def test_chat_media_create():
    media = ChatMediaFactory()
    assert media.pk is not None
