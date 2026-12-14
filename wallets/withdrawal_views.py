from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.permissions import IsVendor

from .models import PayoutMethod, Withdrawal
from .views import WalletPagination, vendor_business
from .withdrawal_serializers import (
    WithdrawalFilterSerializer,
    WithdrawalRequestSerializer,
    WithdrawalSerializer,
)
from .withdrawal_services import request_withdrawal


@extend_schema_view(
    get=extend_schema(
        tags=["wallet"],
        summary="My withdrawals (vendors)",
        parameters=[WithdrawalFilterSerializer],
        responses=WithdrawalSerializer(many=True),
    ),
    post=extend_schema(
        tags=["wallet"],
        summary="Request a withdrawal (vendors)",
        description=(
            "Withdraw from one business's available balance. The amount is "
            "reserved straight away. Send payout_method to pick a saved "
            "method, or leave it out to use the default."
        ),
        request=WithdrawalRequestSerializer,
        responses={201: WithdrawalSerializer},
    ),
)
class WithdrawalListCreateView(generics.ListCreateAPIView):
    serializer_class = WithdrawalSerializer
    permission_classes = (IsAuthenticated, IsVendor)
    pagination_class = WalletPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Withdrawal.objects.none()

        filters = WithdrawalFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        data = filters.validated_data

        withdrawals = Withdrawal.objects.filter(vendor=self.request.user).select_related(
            "business"
        )
        if "business" in data:
            withdrawals = withdrawals.filter(business_id=data["business"])
        if "status" in data:
            withdrawals = withdrawals.filter(status=data["status"])
        return withdrawals

    def create(self, request, *args, **kwargs):
        form = WithdrawalRequestSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data

        business = vendor_business(request.user, data["business"])
        method = None
        if "payout_method" in data:
            method = PayoutMethod.objects.filter(
                vendor=request.user, pk=data["payout_method"]
            ).first()
            if method is None:
                raise ValidationError({"payout_method": "Payout method not found."})

        withdrawal = request_withdrawal(request.user, business, data["amount"], method)
        return Response(
            WithdrawalSerializer(withdrawal).data, status=status.HTTP_201_CREATED
        )


@extend_schema(tags=["wallet"], summary="One of my withdrawals (vendors)")
class WithdrawalDetailView(generics.RetrieveAPIView):
    serializer_class = WithdrawalSerializer
    permission_classes = (IsAuthenticated, IsVendor)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Withdrawal.objects.none()
        return Withdrawal.objects.filter(vendor=self.request.user).select_related(
            "business"
        )
