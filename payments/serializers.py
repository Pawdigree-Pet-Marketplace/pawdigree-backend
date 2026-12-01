from rest_framework import serializers

from .models import Payment


class StartPaymentSerializer(serializers.Serializer):
    """Check what the customer sends to start a payment."""

    order_id = serializers.IntegerField(min_value=1)
    method = serializers.CharField(max_length=30)


class PaymentSerializer(serializers.ModelSerializer):
    """What the frontend sees about a payment."""

    order_status = serializers.CharField(source="order.status", read_only=True)
    order_expires_at = serializers.DateTimeField(source="order.expires_at", read_only=True)
    # These two come from Pesapal's final status response, so they stay
    # empty until the payment is confirmed.
    confirmation_code = serializers.SerializerMethodField()
    payment_channel = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = (
            "id",
            "order",
            "order_status",
            "order_expires_at",
            "method",
            "amount",
            "currency",
            "status",
            "gateway_reference",
            "gateway_transaction_id",
            "confirmation_code",
            "payment_channel",
            "payment_url",
            "paid_at",
            "created_at",
        )
        read_only_fields = fields

    def get_confirmation_code(self, obj):
        return obj.gateway_payload.get("confirmation_code", "")

    def get_payment_channel(self, obj):
        return obj.gateway_payload.get("payment_method", "")
