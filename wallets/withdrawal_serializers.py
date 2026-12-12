from decimal import Decimal

from rest_framework import serializers

from .models import Withdrawal


class WithdrawalRequestSerializer(serializers.Serializer):
    """What a vendor sends to ask for a withdrawal."""

    business = serializers.UUIDField()
    amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    payout_method = serializers.IntegerField(required=False)


class WithdrawalFilterSerializer(serializers.Serializer):
    business = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=Withdrawal.Status.choices, required=False)


class WithdrawalSerializer(serializers.ModelSerializer):
    """A withdrawal as the vendor sees it. Account numbers are always masked."""

    business_name = serializers.CharField(source="business.name", read_only=True)
    masked_account = serializers.CharField(read_only=True)

    class Meta:
        model = Withdrawal
        fields = (
            "id",
            "business",
            "business_name",
            "amount",
            "currency",
            "status",
            "payout_kind",
            "payout_provider",
            "payout_account_name",
            "masked_account",
            "rejection_reason",
            "transfer_reference",
            "paid_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields
