from django.conf import settings
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import IsAdmin, IsCustomer, IsVendor

from .gateways import GatewayError, GatewayEvent, get_gateway
from .methods import PAYMENT_METHODS, POWERED_BY, list_methods
from .models import Payment, SavedPaymentPreference
from .serializers import (
    AdminPaymentFilterSerializer,
    AdminPaymentSerializer,
    PaymentSerializer,
    SavedPaymentPreferenceSerializer,
    StartPaymentSerializer,
    VendorPaymentSerializer,
)
from .services import (
    admin_payments,
    customer_payments,
    process_gateway_event,
    start_payment,
    vendor_payment_items,
    vendor_payments,
)


@extend_schema(
    tags=["payments"],
    summary="Payment methods a customer can choose",
    responses=inline_serializer(
        name="PaymentMethodsResponse",
        fields={
            "methods": serializers.ListField(child=serializers.DictField()),
            "powered_by": serializers.CharField(),
            "currency": serializers.CharField(),
        },
    ),
)
class PaymentMethodListView(APIView):
    """The payment methods a customer can choose from."""

    permission_classes = (IsAuthenticated,)

    def get(self, request):
        return Response(
            {
                "methods": list_methods(),
                "powered_by": POWERED_BY,
                "currency": settings.PAYMENT_CURRENCY,
            }
        )


@extend_schema(
    tags=["payments"],
    summary="Start paying for an order",
    request=StartPaymentSerializer,
    responses={201: PaymentSerializer},
)
class StartPaymentView(APIView):
    """Start paying for an order. Returns the link to send the customer to."""

    permission_classes = (IsAuthenticated,)

    def post(self, request):
        serializer = StartPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payment = start_payment(
            request.user,
            serializer.validated_data["order_id"],
            serializer.validated_data["method"],
        )
        return Response(
            PaymentSerializer(payment).data,
            status=status.HTTP_201_CREATED,
        )


class PaymentStatusView(generics.RetrieveAPIView):
    """The payment for one of the customer's orders. The frontend polls this."""

    serializer_class = PaymentSerializer
    permission_classes = (IsAuthenticated,)
    lookup_field = "order_id"

    def get_queryset(self):
        return Payment.objects.select_related("order").filter(
            order__customer=self.request.user
        )


@extend_schema(
    tags=["payments"],
    summary="Payment gateway webhook (called by the gateway, not the frontend)",
    request=None,
    responses={
        200: OpenApiResponse(description="Acknowledgement in the format the gateway expects."),
        400: OpenApiResponse(description="The webhook could not be read."),
        404: OpenApiResponse(description="No payment matches the event."),
    },
)
class PaymentWebhookView(APIView):
    """Called by the gateway, not by the frontend."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    def post(self, request):
        gateway = get_gateway()
        try:
            event = gateway.read_webhook(request)
        except GatewayError:
            return Response(status=status.HTTP_400_BAD_REQUEST)

        try:
            process_gateway_event(event)
        except NotFound:
            return Response(status=status.HTTP_404_NOT_FOUND)

        return Response(gateway.acknowledgement(event), status=status.HTTP_200_OK)


class SandboxPaymentSimulationSerializer(serializers.Serializer):
    """Validate a simulated sandbox payment result."""

    reference = serializers.CharField(max_length=100)
    result = serializers.ChoiceField(choices=("success", "failed"))


@extend_schema(
    tags=["payments"],
    summary="Simulate a sandbox payment result (development only)",
    description="Only works when DEBUG is on and the sandbox gateway is active. Otherwise it returns 404.",
    request=SandboxPaymentSimulationSerializer,
    responses={200: PaymentSerializer},
)
class SandboxPaymentSimulationView(APIView):
    """Simulate a sandbox result for the customer who owns the payment.

    Development only. This never moves real money.
    """

    permission_classes = (IsAuthenticated,)

    def post(self, request):
        if (
            not settings.DEBUG
            or settings.PAYMENT_GATEWAY_CLASS
            != "payments.gateways.sandbox.SandboxGateway"
        ):
            raise NotFound()

        if getattr(request.user, "role", None) != "CUSTOMER":
            raise PermissionDenied("Only customers can simulate their payments.")

        serializer = SandboxPaymentSimulationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payment = Payment.objects.select_related("order").filter(
            gateway_reference=serializer.validated_data["reference"],
            order__customer=request.user,
        ).first()

        if payment is None:
            raise NotFound("Payment not found.")

        if payment.status != Payment.Status.PENDING:
            raise ValidationError(
                {"payment": "This payment has already been processed."}
            )

        succeeded = serializer.validated_data["result"] == "success"

        event = GatewayEvent(
            reference=payment.gateway_reference,
            transaction_id=payment.gateway_transaction_id,
            succeeded=succeeded,
            amount=payment.amount,
            currency=payment.currency,
            payload={
                "reference": payment.gateway_reference,
                "status": serializer.validated_data["result"],
                "simulated": True,
                "confirmation_code": f"SIM-{payment.gateway_reference}",
                "payment_method": PAYMENT_METHODS.get(payment.method, payment.method),
            },
            failure_reason="" if succeeded else "Simulated sandbox failure.",
        )

        payment = process_gateway_event(event)

        return Response(PaymentSerializer(payment).data)


class SavedPaymentPreferenceListCreateView(generics.ListCreateAPIView):
    """List and create the authenticated customer's saved payment preference."""

    serializer_class = SavedPaymentPreferenceSerializer
    permission_classes = (IsAuthenticated, IsCustomer)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SavedPaymentPreference.objects.none()
        return SavedPaymentPreference.objects.filter(customer=self.request.user)

    def perform_create(self, serializer):
        """Save or update the single preference for this customer."""
        instance, _created = SavedPaymentPreference.objects.update_or_create(
            customer=self.request.user,
            defaults=serializer.validated_data,
        )
        serializer.instance = instance


class SavedPaymentPreferenceRetrieveUpdateDestroyView(
    generics.RetrieveUpdateDestroyAPIView
):
    """Retrieve, update, or delete the authenticated customer's saved preference."""

    serializer_class = SavedPaymentPreferenceSerializer
    permission_classes = (IsAuthenticated, IsCustomer)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SavedPaymentPreference.objects.none()
        return SavedPaymentPreference.objects.filter(customer=self.request.user)


class PaymentPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


@extend_schema(
    tags=["payments"],
    summary="My completed payments",
    description="Only payments that went through, newest first.",
)
class MyPaymentListView(generics.ListAPIView):
    serializer_class = PaymentSerializer
    permission_classes = (IsAuthenticated, IsCustomer)
    pagination_class = PaymentPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Payment.objects.none()
        return customer_payments(self.request.user)


@extend_schema(
    tags=["payments"],
    summary="Completed payments for my products and pets (vendors)",
    description=(
        "Completed payments for orders that include the vendor's items. "
        "vendor_amount is only the vendor's share of the order, and items lists "
        "only the vendor's own items. Gateway details are never included."
    ),
)
class VendorPaymentListView(generics.ListAPIView):
    serializer_class = VendorPaymentSerializer
    permission_classes = (IsAuthenticated, IsVendor)
    pagination_class = PaymentPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Payment.objects.none()
        return vendor_payments(self.request.user)

    def paginate_queryset(self, queryset):
        page = super().paginate_queryset(queryset)
        order_ids = [payment.order_id for payment in page or []]
        self.items_by_order = vendor_payment_items(self.request.user, order_ids)
        return page

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["items_by_order"] = getattr(self, "items_by_order", {})
        return context


@extend_schema(
    tags=["payments"],
    summary="All completed payments (administrators)",
    description=(
        "Filters: date_from and date_to (YYYY-MM-DD, on the paid date), method, and "
        "search (gateway reference, customer email or order number)."
    ),
    parameters=[AdminPaymentFilterSerializer],
)
class AdminPaymentListView(generics.ListAPIView):
    serializer_class = AdminPaymentSerializer
    permission_classes = (IsAdmin,)
    pagination_class = PaymentPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Payment.objects.none()
        filters = AdminPaymentFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        return admin_payments(**filters.validated_data)
