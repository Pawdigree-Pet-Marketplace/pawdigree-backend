from collections.abc import Mapping

from rest_framework import serializers

from accounts.models import User

from .models import (
    CUSTOMER_CATEGORIES,
    VENDOR_CATEGORIES,
    SupportMessage,
    SupportRequest,
)


class StrictInputSerializer(serializers.Serializer):
    """Reject unknown and protected input instead of silently ignoring it."""

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            unknown_fields = set(data) - set(self.fields)
            if unknown_fields:
                raise serializers.ValidationError({
                    field: "This field is not allowed."
                    for field in sorted(unknown_fields)
                })
        return super().to_internal_value(data)


class SupportRequestCreateSerializer(StrictInputSerializer):
    category = serializers.ChoiceField(choices=SupportRequest.Category.choices)
    subject = serializers.CharField(max_length=150, trim_whitespace=True)
    description = serializers.CharField(max_length=3000, trim_whitespace=True)

    def validate_category(self, value):
        requester = self.context["request"].user
        allowed = (
            CUSTOMER_CATEGORIES
            if requester.role == User.Role.CUSTOMER
            else VENDOR_CATEGORIES
        )
        if value not in allowed:
            raise serializers.ValidationError(
                "Category is not valid for this requester type."
            )
        return value


class SupportRequestSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = SupportRequest
        fields = (
            "request_id",
            "ticket_reference",
            "requester_type",
            "category",
            "subject",
            "description",
            "status",
            "created_at",
            "updated_at",
            "resolved_at",
            "closed_at",
        )
        read_only_fields = fields


class SupportMessageCreateSerializer(StrictInputSerializer):
    body = serializers.CharField(
        max_length=2000,
        trim_whitespace=True,
        allow_blank=False,
    )


class SupportMessageSerializer(serializers.ModelSerializer):
    sender_type = serializers.SerializerMethodField()

    class Meta:
        model = SupportMessage
        fields = ("message_id", "sender_type", "body", "created_at")
        read_only_fields = fields

    def get_sender_type(self, obj):
        if obj.sender.role in (User.Role.ADMIN, User.Role.SYSTEM_ADMIN):
            return "SUPPORT"
        return obj.sender.role


class SupportUserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "first_name", "last_name", "email")
        read_only_fields = fields


class AdminSupportRequestSerializer(serializers.ModelSerializer):
    requester = SupportUserSummarySerializer(read_only=True)
    assigned_to = SupportUserSummarySerializer(read_only=True)

    class Meta:
        model = SupportRequest
        fields = (
            "request_id",
            "ticket_reference",
            "requester",
            "requester_type",
            "category",
            "subject",
            "description",
            "status",
            "assigned_to",
            "created_at",
            "updated_at",
            "resolved_at",
            "closed_at",
        )
        read_only_fields = fields


class SupportAssignmentSerializer(StrictInputSerializer):
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        allow_null=True,
        required=True,
    )


class SupportStatusUpdateSerializer(StrictInputSerializer):
    status = serializers.ChoiceField(choices=SupportRequest.Status.choices)
