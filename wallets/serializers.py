from rest_framework import serializers

from .models import WalletEntry


class WalletBusinessFilterSerializer(serializers.Serializer):
    """Optional filter: show the wallet of one of the vendor's businesses."""

    business = serializers.UUIDField(required=False)


class WalletTransactionFilterSerializer(WalletBusinessFilterSerializer):
    entry_type = serializers.ChoiceField(choices=WalletEntry.Type.choices, required=False)
    status = serializers.ChoiceField(choices=WalletEntry.Status.choices, required=False)


class WalletBalanceSerializer(serializers.Serializer):
    """The vendor's wallet figures. business is empty for the combined wallet."""

    business = serializers.UUIDField(allow_null=True)
    currency = serializers.CharField()
    pending = serializers.DecimalField(max_digits=14, decimal_places=2)
    available = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_earned = serializers.DecimalField(max_digits=14, decimal_places=2)
    gross_sales = serializers.DecimalField(max_digits=14, decimal_places=2)
    commission_paid = serializers.DecimalField(max_digits=14, decimal_places=2)
    withdrawn = serializers.DecimalField(max_digits=14, decimal_places=2)
    reserved = serializers.DecimalField(max_digits=14, decimal_places=2)


class WalletEntrySerializer(serializers.ModelSerializer):
    """One line of the vendor's wallet history."""

    business_name = serializers.CharField(source="business.name", read_only=True)
    order_id = serializers.IntegerField(
        source="vendor_order.order_id", read_only=True, allow_null=True
    )

    class Meta:
        model = WalletEntry
        fields = (
            "id",
            "business",
            "business_name",
            "entry_type",
            "status",
            "gross_amount",
            "commission_rate",
            "commission_amount",
            "net_amount",
            "description",
            "order_id",
            "vendor_order",
            "withdrawal",
            "available_at",
            "release_at",
            "created_at",
        )
        read_only_fields = fields
