from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from common.permissions import IsAdmin

from .models import RefundRequest
from .refund_admin_serializers import (
    AdminRefundRequestSerializer,
    RefundProcessSerializer,
    RefundRejectSerializer,
)
from .refund_processing import process_refund_request
from .refund_review import approve_refund_request, reject_refund_request


def _queryset():
    return RefundRequest.objects.select_related(
        "vendor_order__business", "customer", "reviewed_by"
    )


class AdminRefundRequestListView(generics.ListAPIView):
    serializer_class = AdminRefundRequestSerializer
    permission_classes = (IsAdmin,)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return RefundRequest.objects.none()

        queryset = _queryset()
        status_value = self.request.query_params.get("status")
        if status_value:
            status_value = status_value.upper()
            if status_value not in RefundRequest.Status.values:
                raise ValidationError(
                    {"status": f"Use one of: {', '.join(RefundRequest.Status.values)}."}
                )
            queryset = queryset.filter(status=status_value)
        return queryset

    @extend_schema(
        tags=["orders"],
        summary="List refund requests (admin)",
        description="Newest first. Filter with ?status=REQUESTED|APPROVED|REJECTED|PROCESSED.",
        responses={200: AdminRefundRequestSerializer(many=True)},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class AdminRefundRequestDetailView(generics.RetrieveAPIView):
    serializer_class = AdminRefundRequestSerializer
    permission_classes = (IsAdmin,)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return RefundRequest.objects.none()
        return _queryset()

    @extend_schema(
        tags=["orders"],
        summary="Retrieve a refund request (admin)",
        responses={200: AdminRefundRequestSerializer},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class AdminRefundRequestApproveView(generics.GenericAPIView):
    serializer_class = AdminRefundRequestSerializer
    permission_classes = (IsAdmin,)

    @extend_schema(
        tags=["orders"],
        summary="Approve a refund request (admin)",
        description=(
            "Marks a REQUESTED refund request as APPROVED and tells the customer. "
            "This moves no money and does not change the vendor's wallet."
        ),
        request=None,
        responses={200: AdminRefundRequestSerializer},
    )
    def post(self, request, pk):
        refund = approve_refund_request(pk, request.user)
        return Response(AdminRefundRequestSerializer(_queryset().get(pk=refund.pk)).data)


class AdminRefundRequestRejectView(generics.GenericAPIView):
    serializer_class = RefundRejectSerializer
    permission_classes = (IsAdmin,)

    @extend_schema(
        tags=["orders"],
        summary="Reject a refund request (admin)",
        description=(
            "Rejects a REQUESTED or APPROVED refund request. A reason is required "
            "and is shown to the customer."
        ),
        request=RefundRejectSerializer,
        responses={200: AdminRefundRequestSerializer},
    )
    def post(self, request, pk):
        serializer = RefundRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refund = reject_refund_request(pk, request.user, serializer.validated_data["reason"])
        return Response(AdminRefundRequestSerializer(_queryset().get(pk=refund.pk)).data)


class AdminRefundRequestProcessView(generics.GenericAPIView):
    serializer_class = RefundProcessSerializer
    permission_classes = (IsAdmin,)

    @extend_schema(
        tags=["orders"],
        summary="Record that a refund was paid back (admin)",
        description=(
            "Only for an APPROVED refund request. Pay the customer from the "
            "gateway's dashboard first, then send the gateway's reference "
            "here. The request becomes PROCESSED and the vendor's share is "
            "taken from their wallet, which can go negative. The reference "
            "must be new."
        ),
        request=RefundProcessSerializer,
        responses={200: AdminRefundRequestSerializer},
    )
    def post(self, request, pk):
        serializer = RefundProcessSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        refund = process_refund_request(
            pk, request.user, serializer.validated_data["gateway_reference"]
        )
        return Response(AdminRefundRequestSerializer(_queryset().get(pk=refund.pk)).data)
