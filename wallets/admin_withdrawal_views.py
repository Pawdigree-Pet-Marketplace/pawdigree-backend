from decimal import Decimal

from django.conf import settings
from django.db.models import DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.services import record as record_audit
from common.permissions import IsAdmin

from .admin_withdrawal_serializers import (
    AdminWithdrawalDetailSerializer,
    AdminWithdrawalSerializer,
    AdminWithdrawalSummarySerializer,
    WithdrawalMarkPaidSerializer,
    WithdrawalRejectSerializer,
)
from .models import Withdrawal
from .views import WalletPagination
from .withdrawal_review import (
    approve_withdrawal,
    mark_withdrawal_paid,
    reject_withdrawal,
)
from .withdrawal_serializers import WithdrawalFilterSerializer


def admin_withdrawals():
    return Withdrawal.objects.select_related("vendor", "business", "reviewed_by")


@extend_schema_view(
    get=extend_schema(
        tags=["wallet"],
        summary="All withdrawal requests (administrators)",
        parameters=[WithdrawalFilterSerializer],
        responses=AdminWithdrawalSerializer(many=True),
    ),
)
class AdminWithdrawalListView(generics.ListAPIView):
    serializer_class = AdminWithdrawalSerializer
    permission_classes = (IsAdmin,)
    pagination_class = WalletPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Withdrawal.objects.none()

        filters = WithdrawalFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        data = filters.validated_data

        withdrawals = admin_withdrawals()
        if "business" in data:
            withdrawals = withdrawals.filter(business_id=data["business"])
        if "status" in data:
            withdrawals = withdrawals.filter(status=data["status"])
        return withdrawals


@extend_schema(
    tags=["wallet"],
    summary="One withdrawal with the full account number (administrators)",
    description="Every view of the full account number is written to the audit log.",
)
class AdminWithdrawalDetailView(generics.RetrieveAPIView):
    serializer_class = AdminWithdrawalDetailSerializer
    permission_classes = (IsAdmin,)
    queryset = admin_withdrawals()

    def retrieve(self, request, *args, **kwargs):
        withdrawal = self.get_object()
        record_audit(
            actor=request.user,
            action="withdrawal.account_viewed",
            target=withdrawal,
            details={"business": str(withdrawal.business_id)},
        )
        return Response(self.get_serializer(withdrawal).data)


class AdminWithdrawalApproveView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(
        tags=["wallet"],
        summary="Approve a withdrawal (administrators)",
        request=None,
        responses=AdminWithdrawalSerializer,
    )
    def post(self, request, pk):
        withdrawal = approve_withdrawal(pk, request.user)
        return Response(AdminWithdrawalSerializer(withdrawal).data)


class AdminWithdrawalRejectView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(
        tags=["wallet"],
        summary="Reject a withdrawal and return the money (administrators)",
        request=WithdrawalRejectSerializer,
        responses=AdminWithdrawalSerializer,
    )
    def post(self, request, pk):
        form = WithdrawalRejectSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        withdrawal = reject_withdrawal(pk, request.user, form.validated_data["reason"])
        return Response(AdminWithdrawalSerializer(withdrawal).data)


class AdminWithdrawalMarkPaidView(APIView):
    permission_classes = (IsAdmin,)

    @extend_schema(
        tags=["wallet"],
        summary="Mark an approved withdrawal as paid (administrators)",
        request=WithdrawalMarkPaidSerializer,
        responses=AdminWithdrawalSerializer,
    )
    def post(self, request, pk):
        form = WithdrawalMarkPaidSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        withdrawal = mark_withdrawal_paid(
            pk, request.user, form.validated_data["transfer_reference"]
        )
        return Response(AdminWithdrawalSerializer(withdrawal).data)


def _total(status):
    return Coalesce(
        Sum("amount", filter=Q(status=status)),
        Value(Decimal(0)),
        output_field=DecimalField(max_digits=14, decimal_places=2),
    )


@extend_schema(
    tags=["wallet"],
    summary="Withdrawal totals by status (administrators)",
    responses=AdminWithdrawalSummarySerializer,
)
class AdminWithdrawalSummaryView(APIView):
    permission_classes = (IsAdmin,)

    def get(self, request):
        totals = Withdrawal.objects.aggregate(
            requested=_total(Withdrawal.Status.REQUESTED),
            approved=_total(Withdrawal.Status.APPROVED),
            paid=_total(Withdrawal.Status.PAID),
        )
        totals["currency"] = settings.PAYMENT_CURRENCY
        return Response(AdminWithdrawalSummarySerializer(totals).data)
