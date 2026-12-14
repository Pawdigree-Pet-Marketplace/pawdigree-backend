from django.conf import settings
from rest_framework import serializers

from .models import RefundRequest


class AdminRefundRequestSerializer(serializers.ModelSerializer):
    vendor_order_id = serializers.ReadOnlyField()
    order_id = serializers.ReadOnlyField(source="vendor_order.order_id")
    business_id = serializers.ReadOnlyField(source="vendor_order.business_id")
    business_name = serializers.CharField(
        source="vendor_order.business.name", read_only=True
    )
    customer_id = serializers.ReadOnlyField()
    customer_email = serializers.CharField(source="customer.email", read_only=True)
    reviewed_by_id = serializers.ReadOnlyField()
    processed_by_id = serializers.ReadOnlyField()
    currency = serializers.SerializerMethodField()

    class Meta:
        model = RefundRequest
        fields = (
            "id", "vendor_order_id", "order_id", "business_id", "business_name",
            "customer_id", "customer_email", "reason", "description", "amount",
            "currency", "status", "reviewed_by_id", "reviewed_at",
            "rejection_reason", "processed_by_id", "processed_at",
            "gateway_reference", "created_at", "updated_at",
        )
        read_only_fields = fields

    def get_currency(self, obj):
        return settings.PAYMENT_CURRENCY


class RefundRejectSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1000)


class RefundProcessSerializer(serializers.Serializer):
    gateway_reference = serializers.CharField(max_length=100)
