from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response

from common.permissions import IsCustomer

from .models import RefundRequest
from .refund_requests import create_refund_request
from .refund_serializers import (
    RefundRequestCreateSerializer,
    RefundRequestSerializer,
)


class CustomerRefundRequestListCreateView(generics.ListCreateAPIView):
    """List my refund requests, or ask for a refund on a delivered order."""

    serializer_class = RefundRequestSerializer
    permission_classes = (IsCustomer,)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return RefundRequest.objects.none()

        return RefundRequest.objects.filter(
            customer=self.request.user
        ).select_related("vendor_order__business")

    @extend_schema(
        tags=["orders"],
        summary="List my refund requests",
        responses={200: RefundRequestSerializer(many=True)},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["orders"],
        summary="Ask for a refund on a delivered order",
        description=(
            "Creates a refund request for one vendor order. The order must be "
            "delivered and inside the return window, with no other open "
            "request. This moves no money: an admin reviews the request first."
        ),
        request=RefundRequestCreateSerializer,
        responses={201: RefundRequestSerializer},
    )
    def post(self, request, *args, **kwargs):
        serializer = RefundRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        refund = create_refund_request(
            request.user,
            data["vendor_order"],
            data["reason"],
            data["description"],
            data.get("amount"),
        )
        refund = self.get_queryset().get(pk=refund.pk)
        return Response(
            RefundRequestSerializer(refund).data,
            status=status.HTTP_201_CREATED,
        )


class CustomerRefundRequestDetailView(generics.RetrieveAPIView):
    """One of my refund requests."""

    serializer_class = RefundRequestSerializer
    permission_classes = (IsCustomer,)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return RefundRequest.objects.none()

        return RefundRequest.objects.filter(
            customer=self.request.user
        ).select_related("vendor_order__business")

    @extend_schema(
        tags=["orders"],
        summary="Retrieve one of my refund requests",
        responses={200: RefundRequestSerializer},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)
