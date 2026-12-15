from rest_framework import serializers

from .models import Withdrawal


class AdminWithdrawalSerializer(serializers.ModelSerializer):
    """A withdrawal in the admin list. The account number stays masked."""

    vendor_email = serializers.EmailField(source="vendor.email", read_only=True)
    business_name = serializers.CharField(source="business.name", read_only=True)
    masked_account = serializers.CharField(read_only=True)
    reviewed_by_email = serializers.EmailField(
        source="reviewed_by.email", read_only=True, allow_null=True
    )

    class Meta:
        model = Withdrawal
        fields = (
            "id",
            "vendor",
            "vendor_email",
            "business",
            "business_name",
            "amount",
            "currency",
            "status",
            "payout_kind",
            "payout_provider",
            "payout_account_name",
            "masked_account",
            "reviewed_by",
            "reviewed_by_email",
            "reviewed_at",
            "rejection_reason",
            "transfer_reference",
            "paid_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class AdminWithdrawalDetailSerializer(AdminWithdrawalSerializer):
    """One withdrawal for the admin who pays it: includes the full account number."""

    account_number = serializers.CharField(read_only=True)

    class Meta(AdminWithdrawalSerializer.Meta):
        fields = (*AdminWithdrawalSerializer.Meta.fields, "account_number")
        read_only_fields = fields


class WithdrawalRejectSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class WithdrawalMarkPaidSerializer(serializers.Serializer):
    transfer_reference = serializers.CharField(max_length=100)


class AdminWithdrawalSummarySerializer(serializers.Serializer):
    """Money totals per status for the admin wallet dashboard."""

    currency = serializers.CharField()
    requested = serializers.DecimalField(max_digits=14, decimal_places=2)
    approved = serializers.DecimalField(max_digits=14, decimal_places=2)
    paid = serializers.DecimalField(max_digits=14, decimal_places=2)
