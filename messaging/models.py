import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from common.models import TimeStampedModel


class Conversation(TimeStampedModel):
    conversation_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations",
    )
    vendor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="vendor_conversations",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="conversations",
    )
    subject = models.CharField(max_length=150, blank=True, default="")
    last_message_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ("-last_message_at", "-created_at")
        constraints = (
            models.UniqueConstraint(
                fields=("customer", "business"),
                name="unique_customer_business_conversation",
            ),
        )

    def clean(self):
        super().clean()
        if self.vendor_id and self.business_id:
            if self.business.vendor_id != self.vendor_id:
                raise ValidationError({"vendor": "Vendor must own the conversation business."})

    def __str__(self):
        return f"Conversation {self.conversation_id} - {self.business_id}"


class Message(TimeStampedModel):
    message_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_messages",
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="received_messages",
    )
    body = models.TextField(max_length=2000)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("created_at", "message_id")

    def clean(self):
        super().clean()
        if self.conversation_id and self.sender_id and self.recipient_id:
            participants = {
                self.conversation.customer_id,
                self.conversation.vendor_id,
            }
            if self.sender_id not in participants:
                raise ValidationError({"sender": "Sender must be a conversation participant."})
            if self.recipient_id not in participants:
                raise ValidationError({"recipient": "Recipient must be a conversation participant."})
            if self.sender_id == self.recipient_id:
                raise ValidationError({"recipient": "Sender and recipient must be different users."})

    def __str__(self):
        return f"Message {self.message_id}"
