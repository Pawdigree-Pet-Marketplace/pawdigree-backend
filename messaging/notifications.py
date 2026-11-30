from accounts.models import User
from common.display import safe_display_name
from notification.models import Notification
from notification.services import create_notification


T = Notification.Type


def notify_conversation_new(conversation_id):
    from .models import Conversation

    conversation = Conversation.objects.select_related("customer", "vendor", "business").get(
        pk=conversation_id
    )
    create_notification(
        conversation.vendor,
        T.CONVERSATION_NEW,
        f"New conversation with {safe_display_name(conversation.customer)}.",
        reference_id=str(conversation.pk),
        reference_type="conversation",
        business=conversation.business,
        event_key=f"conversation-new:{conversation.pk}",
    )


def notify_conversation_message(message_id):
    from .models import Message

    message = Message.objects.select_related(
        "conversation__business", "sender", "recipient"
    ).get(pk=message_id)
    conversation = message.conversation
    sender_fallback = (
        "Customer"
        if message.sender.role == User.Role.CUSTOMER
        else "Vendor"
    )
    sender_name = safe_display_name(message.sender, fallback=sender_fallback)
    create_notification(
        message.recipient,
        T.CONVERSATION_MESSAGE,
        f"New message from {sender_name}.",
        reference_id=str(conversation.pk),
        reference_type="conversation",
        business=conversation.business,
        event_key=f"conversation-message:{message.pk}",
    )
