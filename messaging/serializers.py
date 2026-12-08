import uuid

from rest_framework import serializers

from common.display import safe_display_name

from .models import Conversation, Message


class ConversationCreateSerializer(serializers.Serializer):
    business = serializers.UUIDField()
    subject = serializers.CharField(max_length=150, required=False, allow_blank=True, trim_whitespace=True, default="")
    message = serializers.CharField(max_length=2000, required=True, trim_whitespace=True)

    def validate(self, attrs):
        if "message" in attrs and not attrs["message"]:
            raise serializers.ValidationError({"message": "This field may not be blank."})
        return attrs


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = (
            "message_id", "conversation", "sender", "recipient", "body",
            "is_read", "read_at", "created_at",
        )
        read_only_fields = (
            "message_id", "conversation", "sender", "recipient", "is_read",
            "read_at", "created_at",
        )


class MessageCreateSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=2000, trim_whitespace=True)


class ConversationSerializer(serializers.ModelSerializer):
    customer_id = serializers.IntegerField(read_only=True)
    customer_name = serializers.SerializerMethodField()
    vendor_id = serializers.IntegerField(read_only=True)
    business_id = serializers.UUIDField(read_only=True)
    business_name = serializers.CharField(source="business.name", read_only=True)
    last_message_preview = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = (
            "conversation_id", "customer_id", "customer_name", "vendor_id",
            "business_id", "business_name", "subject", "last_message_preview",
            "last_message_at", "unread_count", "created_at", "updated_at",
        )
        read_only_fields = fields

    def get_customer_name(self, obj) -> str:
        return safe_display_name(obj.customer)

    def get_last_message_preview(self, obj) -> str | None:
        if hasattr(obj, "_last_message_preview"):
            return obj._last_message_preview
        message = obj.messages.order_by("-created_at", "-message_id").first()
        return message.body if message else None

    def get_unread_count(self, obj) -> int:
        if hasattr(obj, "_unread_count"):
            return obj._unread_count
        request = self.context.get("request")
        if request is None:
            return 0
        return obj.messages.filter(recipient=request.user, is_read=False).count()
