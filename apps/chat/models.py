from django.db import models
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _
from django.core.validators import FileExtensionValidator

from apps.property.models import Property, PropertyAnnouncement, RentalRequest
from project_backend.models import BaseModel

User = get_user_model()


class ChatRoom(BaseModel):
    class Meta:
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['-updated_at']),
            models.Index(fields=['chat_type', 'is_active']),
        ]

    CHAT_TYPE_CHOICES = [
        ('private', _('Private Chat')),
        ('group', _('Group Chat')),
        ('tenant_homeowner', _('Tenant-Homeowner Chat')),
        ('support', _('Support Chat')),
    ]

    name = models.CharField(max_length=255, default="Default Chat name", help_text=_("Name for group chats"))
    chat_type = models.CharField(max_length=20, choices=CHAT_TYPE_CHOICES, default='private')
    participants = models.ManyToManyField(User, related_name='chat_rooms')

    # For tenant-homeowner chats
    rental_request = models.ForeignKey(RentalRequest, on_delete=models.CASCADE, related_name="request_chats")
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="chat_rooms", help_text=_("Related property ID"))
    announcement = models.ForeignKey(PropertyAnnouncement, on_delete=models.CASCADE, related_name="announcement_chat_rooms", help_text=_("Related announcement ID"))

    # Status
    is_active = models.BooleanField(default=True)
    is_archived = models.BooleanField(default=False)

    def __str__(self):
        if self.name:
            return f"{self.id} - {self.name}"
        participants = self.participants.all()[:2]
        return f"Chat -ID:{self.id}- {', '.join([p.username for p in participants])}"

    # def get_unread_count(self, user):
    #     """Get unread message count for a specific user"""
    #     participant = self.participants_details.filter(user=user).first()
    #     if participant:
    #         return self.messages.filter(
    #             created_at__gt=participant.last_read_at
    #         ).exclude(sender=user).count()
    #     return 0


# class ChatParticipant(models.Model):
#     class Meta:
#         # unique_together = ['chat_room', 'user']
#         ordering = ['joined_at']
#         indexes = [
#             models.Index(fields=['user', 'chat_room']),
#         ]
#
#     ROLE_CHOICES = [
#         ('member', _('Member')),
#         ('admin', _('Admin')),
#         ('owner', _('Owner')),
#         ('tenant', _('Tenant')),
#         ('homeowner', _('Homeowner')),
#     ]
#
#     chat_room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name='participants_details')
#     user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='participant_details')
#     role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='member')
#
#     # Tracking
#     joined_at = models.DateTimeField(auto_now_add=True)
#     last_read_at = models.DateTimeField(auto_now_add=True)
#
#     # Settings
#     is_muted = models.BooleanField(default=False)
#     is_pinned = models.BooleanField(default=False)
#
#     # Permissions
#     can_send_messages = models.BooleanField(default=True)
#
#     def __str__(self):
#         return f"{self.user} in {self.chat_room}"
class ChatMedia(BaseModel):
    class Meta:
        db_table = "chat_media"
        verbose_name = "Chat Media"
        verbose_name_plural = "Chat Medias"
        indexes = [
            models.Index(fields=['uploaded_by', '-created_at']),
        ]

    FILE_TYPE_CHOICES = [
        ('text', _('Text')),
        ('image', _('Image')),
        ('file', _('File')),
        ('audio', _('Audio')),
        ('video', _('Video')),
        ('system', _('System Message')),
        ('location', _('Location')),
    ]

    type = models.CharField(max_length=20, choices=FILE_TYPE_CHOICES)
    file = models.FileField(upload_to="chat_files/")
    # Tracks who uploaded this attachment so the WebSocket consumer can
    # reject `file_ids` that reference another user's ChatMedia. Nullable
    # for legacy rows created before this field existed.
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='chat_media_uploads',
    )


class Message(BaseModel):
    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['chat_room', 'created_at']),
            models.Index(fields=['sender', 'created_at']),
            models.Index(fields=['-created_at']),
        ]

    MESSAGE_TYPE_CHOICES = [
        ('text', _('Text')),
        ('image', _('Image')),
        ('file', _('File')),
        ('audio', _('Audio')),
        ('video', _('Video')),
        ('system', _('System Message')),
        ('location', _('Location')),
    ]

    chat_room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='sent_messages')

    # Content
    message_type = models.CharField(max_length=20, choices=MESSAGE_TYPE_CHOICES, default='text')
    content = models.TextField(blank=True, null=True)

    # Reply/Thread
    reply_to = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='replies')

    # Metadata
    edited_at = models.DateTimeField(null=True, blank=True)
    # is_pinned = models.BooleanField(default=False)

    # Read receipts: every user who has read the message. The sender is
    # added on save so they always count as read for their own message.
    read_by = models.ManyToManyField(User, related_name='read_messages', blank=True)
    file = models.ManyToManyField(ChatMedia, related_name="chat_files", blank=True)
    # Convenience boolean — flipped to True when ANY recipient marks the
    # message as read. Kept alongside read_by for cheap unread counts.
    is_read = models.BooleanField(default=False)

    def __str__(self):
        return f"Message from {self.sender} at {self.created_at}"

    # def mark_as_read(self, user):
    #     """Mark message as read by user"""
    #     MessageReadReceipt.objects.get_or_create(
    #         message=self,
    #         user=user,
    #         defaults={'read_at': models.functions.Now()}
    #     )


# class MessageAttachment(models.Model):
#     """
#     File attachments for messages
#     """
#     message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='attachments')
#
#     file = models.FileField(
#         upload_to='chat/attachments/%Y/%m/%d/',
#         validators=[FileExtensionValidator(
#             allowed_extensions=['jpg', 'jpeg', 'png', 'gif', 'pdf', 'doc', 'docx',
#                                 'xls', 'xlsx', 'txt', 'mp4', 'mp3', 'wav', 'zip']
#         )]
#     )
#     file_name = models.CharField(max_length=255)
#     file_size = models.BigIntegerField(help_text=_("File size in bytes"))
#     file_type = models.CharField(max_length=100)
#
#     # Thumbnails for images/videos
#     thumbnail = models.ImageField(upload_to='chat/thumbnails/', blank=True, null=True)
#
#     uploaded_at = models.DateTimeField(auto_now_add=True)
#
#     class Meta:
#         ordering = ['uploaded_at']
#
#     def __str__(self):
#         return f"Attachment: {self.file_name}"


# class MessageReaction(models.Model):
#     """
#     Emoji reactions to messages
#     """
#     REACTION_CHOICES = [
#         ('👍', 'Thumbs Up'),
#         ('❤️', 'Heart'),
#         ('😂', 'Laughing'),
#         ('😮', 'Surprised'),
#         ('😢', 'Sad'),
#         ('😡', 'Angry'),
#         ('🎉', 'Party'),
#         ('🔥', 'Fire'),
#     ]
#
#     message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='reactions')
#     user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='message_reactions')
#     emoji = models.CharField(max_length=10, choices=REACTION_CHOICES)
#     created_at = models.DateTimeField(auto_now_add=True)
#
#     class Meta:
#         unique_together = ['message', 'user', 'emoji']
#         ordering = ['created_at']
#
#     def __str__(self):
#         return f"{self.user.username} reacted {self.emoji}"
#
#
# class ChatNotification(models.Model):
#     """
#     Notifications for chat events
#     """
#     NOTIFICATION_TYPE_CHOICES = [
#         ('new_message', _('New Message')),
#         ('mention', _('Mentioned')),
#         ('reply', _('Reply')),
#         ('added_to_chat', _('Added to Chat')),
#         ('removed_from_chat', _('Removed from Chat')),
#     ]
#
#     user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='chat_notifications')
#     chat_room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name='notifications')
#     message = models.ForeignKey(Message, on_delete=models.CASCADE, null=True, blank=True)
#
#     notification_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPE_CHOICES)
#     content = models.TextField()
#
#     is_read = models.BooleanField(default=False)
#     created_at = models.DateTimeField(auto_now_add=True)
#
#     class Meta:
#         ordering = ['-created_at']
#         indexes = [
#             models.Index(fields=['user', 'is_read', '-created_at']),
#         ]
#
#     def __str__(self):
#         return f"Notification for {self.user.username}: {self.notification_type}"
#
#
# class TypingIndicator(models.Model):
#     """
#     Track who is currently typing in a chat room (cache or Redis recommended in production)
#     """
#     chat_room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE, related_name='typing_indicators')
#     user = models.ForeignKey(User, on_delete=models.CASCADE)
#     started_at = models.DateTimeField(auto_now=True)
#
#     class Meta:
#         unique_together = ['chat_room', 'user']
#         indexes = [
#             models.Index(fields=['chat_room', 'started_at']),
#         ]
#
#     def __str__(self):
#         return f"{self.user.username} typing in {self.chat_room}"