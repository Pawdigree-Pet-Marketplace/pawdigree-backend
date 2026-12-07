from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from accounts.models import User
from notification.services import after_commit

from .models import Conversation, Message
from .notifications import notify_conversation_message, notify_conversation_new


def _participant(conversation, user):
    if user.role == User.Role.CUSTOMER and conversation.customer_id == user.pk:
        return True
    if user.role == User.Role.VENDOR:
        if conversation.vendor_id == user.pk and conversation.business.vendor_id == user.pk:
            return True
    return False


def get_participant_conversation(conversation_id, user):
    try:
        conversation = (
            Conversation.objects.select_related("customer", "vendor", "business")
            .get(conversation_id=conversation_id)
        )
    except Conversation.DoesNotExist:
        raise NotFound("Conversation not found.")
    if not _participant(conversation, user):
        raise NotFound("Conversation not found.")
    return conversation


def create_or_get_conversation(customer, business, subject, body):
    if customer.role != User.Role.CUSTOMER:
        raise PermissionDenied("Only customers can start conversations.")

    conversation = None
    created = False
    with transaction.atomic():
        conversation = (
            Conversation.objects.select_for_update()
            .filter(customer=customer, business=business)
            .first()
        )
        if conversation is None:
            try:
                with transaction.atomic():
                    conversation = Conversation.objects.create(
                        customer=customer,
                        vendor=business.vendor,
                        business=business,
                        subject=(subject or "").strip(),
                    )
                created = True
            except IntegrityError:
                conversation = (
                    Conversation.objects.select_for_update()
                    .get(customer=customer, business=business)
                )

        message = Message.objects.create(
            conversation=conversation,
            sender=customer,
            recipient=business.vendor,
            body=body,
        )
        conversation.last_message_at = message.created_at
        conversation.save(update_fields=["last_message_at", "updated_at"])

        after_commit(lambda: notify_conversation_message(message.pk))
        if created:
            after_commit(lambda: notify_conversation_new(conversation.pk))

    return conversation, message, created


def create_reply(conversation_id, sender, body):
    conversation = get_participant_conversation(conversation_id, sender)
    recipient_id = (
        conversation.vendor_id
        if sender.pk == conversation.customer_id
        else conversation.customer_id
    )

    with transaction.atomic():
        message = Message.objects.create(
            conversation=conversation,
            sender=sender,
            recipient_id=recipient_id,
            body=body,
        )
        conversation.last_message_at = message.created_at
        conversation.save(update_fields=["last_message_at", "updated_at"])
        after_commit(lambda: notify_conversation_message(message.pk))

    return message


def mark_conversation_read(conversation_id, user):
    conversation = get_participant_conversation(conversation_id, user)
    now = timezone.now()
    with transaction.atomic():
        unread = Message.objects.select_for_update().filter(
            conversation=conversation,
            recipient=user,
            is_read=False,
        )
        marked_read = unread.count()
        unread.update(is_read=True, read_at=now)

    unread_count = Message.objects.filter(
        conversation=conversation,
        recipient=user,
        is_read=False,
    ).count()
    return marked_read, unread_count
