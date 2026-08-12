import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.chat.models import ChatRoom
from apps.common.choices import RentalRequestChoices
from apps.property.models import RentalRequest

logger = logging.getLogger(__name__)


@receiver(post_save, sender=ChatRoom)
def move_request_to_discussion(sender, instance, created, **kwargs):
    if not created:
        return

    request_id = instance.rental_request_id
    if not request_id:
        return

    updated = RentalRequest.objects.filter(
        id=request_id,
        status=RentalRequestChoices.PENDING,
    ).update(status=RentalRequestChoices.DISCUSSION)

    if updated:
        logger.info(
            "RentalRequest #%s PENDING -> DISCUSSION (chat #%s yaratildi)",
            request_id, instance.pk,
        )