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

    def get_confirmation_code(self, obj) -> str:
        return obj.gateway_payload.get("confirmation_code", "")

    def get_payment_channel(self, obj) -> str:
        return obj.gateway_payload.get("payment_method", "")


class AdminPaymentSerializer(PaymentSerializer):
    """The payment plus who paid, for administrators."""

    customer_id = serializers.IntegerField(source="order.customer_id", read_only=True)
    customer_email = serializers.EmailField(source="order.customer.email", read_only=True)

    class Meta(PaymentSerializer.Meta):
        fields = PaymentSerializer.Meta.fields + ("customer_id", "customer_email")
        read_only_fields = fields


class VendorPaymentSerializer(serializers.ModelSerializer):
    """What a vendor sees: their own share and items, nothing about the gateway."""

    vendor_amount = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    items = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = ("id", "order", "status", "currency", "vendor_amount", "paid_at", "items")
        read_only_fields = fields

    def get_items(self, obj) -> list[dict]:
        return self.context.get("items_by_order", {}).get(obj.order_id, [])


class AdminPaymentFilterSerializer(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    method = serializers.CharField(required=False, allow_blank=True)
    search = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        start, end = attrs.get("date_from"), attrs.get("date_to")
        if start and end and start > end:
            raise serializers.ValidationError(
                {"date_from": "date_from cannot be after date_to."}
            )
        return attrs