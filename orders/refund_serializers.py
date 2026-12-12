from decimal import Decimal

from django.conf import settings
from rest_framework import serializers

from .models import RefundRequest


class RefundRequestCreateSerializer(serializers.Serializer):
    """What a customer sends to ask for a refund on a delivered vendor order."""

    vendor_order = serializers.IntegerField(min_value=1)
    reason = serializers.ChoiceField(choices=RefundRequest.Reason.choices)
    description = serializers.CharField(max_length=2000)
    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        min_value=Decimal("0.01"),
        help_text="Leave out to ask for the full remaining amount.",
    )


class RefundRequestSerializer(serializers.ModelSerializer):
    vendor_order_id = serializers.IntegerField(read_only=True)
    order_id = serializers.IntegerField(source="vendor_order.order_id", read_only=True)
    business_name = serializers.CharField(
        source="vendor_order.business.name", read_only=True
    )
    currency = serializers.SerializerMethodField()

    class Meta:
        model = RefundRequest
        fields = (
            "id", "vendor_order_id", "order_id", "business_name", "reason",
            "description", "amount", "currency", "status",
            "rejection_reason", "created_at", "updated_at",
        )
        read_only_fields = fields

    def get_currency(self, obj):
        return settings.PAYMENT_CURRENCY
