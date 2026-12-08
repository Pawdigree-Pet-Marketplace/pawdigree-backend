"""Vendor transaction lists: merchandise orders, pet sales and bookings.

These only read. Checkout, payment and status changes are untouched; vendors
keep changing statuses through the existing PATCH endpoints.
"""

from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers as rf
import uuid
from decimal import Decimal

from django.conf import settings
from django.db.models import Count, DecimalField, Exists, OuterRef, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from adoptions.models import AdoptionApplication
from bookings.models import Booking
from businesses.models import Business
from common.pagination import VendorTransactionPagination
from common.permissions import IsVendor
from orders.models import Order, OrderItem, VendorOrder
from payments.models import PaymentRefund
from pets.models import Pet
from services.models import Service

from .serializers import (
    BookingTransactionSerializer,
    OrderTransactionSerializer,
    PetSaleTransactionSerializer,
)

ORDER_STATUSES = [
    VendorOrder.Status.PAID.value,
    VendorOrder.Status.PROCESSING.value,
    VendorOrder.Status.SHIPPED.value,
    VendorOrder.Status.DELIVERED.value,
    VendorOrder.Status.CANCELLED.value,
]
RESERVED = "RESERVED"
PET_SALE_STATUSES = ORDER_STATUSES + [RESERVED]

BUSINESS_PARAM = OpenApiParameter(
    "business",
    OpenApiTypes.UUID,
    description=(
        "Only this business. Leave it out to get every business the vendor owns."
    ),
)


def _items(**lookup):
    """Order items of the vendor order being filtered."""
    return OrderItem.objects.filter(vendor_order=OuterRef("pk"), **lookup)


def _vendor_orders(user, business_id):
    queryset = (
        VendorOrder.objects.filter(business__vendor=user)
        .select_related("order", "order__payment", "order__customer", "business")
        .prefetch_related("items__product", "items__pet")
        .order_by("-created_at", "-id")
    )
    if business_id:
        queryset = queryset.filter(business_id=business_id)
    return queryset


class VendorTransactionListView(generics.ListAPIView):
    """Shared rules: vendors only, optional business filter, optional status."""

    permission_classes = (IsVendor,)
    pagination_class = VendorTransactionPagination
    allowed_statuses = ()

    def business_id(self):
        raw = self.request.query_params.get("business")
        if not raw:
            return None
        try:
            business_id = uuid.UUID(raw)
        except ValueError:
            raise ValidationError({"business": "Not a valid business id."})
        owned = Business.objects.filter(pk=business_id, vendor=self.request.user)
        if not owned.exists():
            raise NotFound("Business not found.")
        return business_id

    def status_value(self):
        value = self.request.query_params.get("status")
        if value and value not in self.allowed_statuses:
            raise ValidationError({"status": "Not a valid status."})
        return value or None


@extend_schema(
    tags=["vendor-transactions"],
    summary="List my merchandise orders",
    description=(
        "Paid orders for merchandise only, newest first. Pet sales and "
        "service bookings are not included."
    ),
    parameters=[
        BUSINESS_PARAM,
        OpenApiParameter(
            "status", str, description="PAID, PROCESSING, SHIPPED, DELIVERED or CANCELLED."
        ),
    ],
)
class VendorOrderTransactionListView(VendorTransactionListView):
    serializer_class = OrderTransactionSerializer
    allowed_statuses = ORDER_STATUSES

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return VendorOrder.objects.none()

        queryset = _vendor_orders(self.request.user, self.business_id())
        queryset = queryset.filter(order__status=Order.Status.PAID).filter(
            Exists(_items(product__isnull=False)),
            ~Exists(_items(pet__isnull=False)),
        )
        status_value = self.status_value()
        if status_value:
            queryset = queryset.filter(status=status_value)
        return queryset


@extend_schema(
    tags=["vendor-transactions"],
    summary="List my pet sales",
    description=(
        "Paid pet sales, plus pets being held for a customer who has not paid "
        "yet. sale_state is PAID or RESERVED; a reservation also shows "
        "reservation_expires_at. A hold appears only while the pet is "
        "actually reserved and the payment window is still open. Adoption "
        "applications are not included."
    ),
    parameters=[
        BUSINESS_PARAM,
        OpenApiParameter(
            "status",
            str,
            description=(
                "PAID, PROCESSING, SHIPPED, DELIVERED, CANCELLED, or RESERVED "
                "for unpaid holds only."
            ),
        ),
    ],
)
class VendorPetSaleTransactionListView(VendorTransactionListView):
    serializer_class = PetSaleTransactionSerializer
    allowed_statuses = PET_SALE_STATUSES

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return VendorOrder.objects.none()

        queryset = _vendor_orders(self.request.user, self.business_id())
        queryset = queryset.filter(Exists(_items(pet__isnull=False))).annotate(
            has_reserved_pet=Exists(
                _items(pet__adoption_status=Pet.AdoptionStatus.RESERVED)
            )
        )
        paid = Q(order__status=Order.Status.PAID)
        reserved = Q(
            has_reserved_pet=True,
            order__status=Order.Status.PENDING_PAYMENT,
            status=VendorOrder.Status.PENDING_PAYMENT,
            order__expires_at__gt=timezone.now(),
        )
        status_value = self.status_value()
        if status_value == RESERVED:
            return queryset.filter(reserved)
        if status_value:
            return queryset.filter(paid, status=status_value)
        return queryset.filter(paid | reserved)


@extend_schema(
    tags=["vendor-transactions"],
    summary="List my service bookings",
    description=(
        "Service bookings only, newest first. Merchandise orders and pet "
        "sales are not included."
    ),
    parameters=[
        BUSINESS_PARAM,
        OpenApiParameter(
            "status",
            str,
            description="pending, accepted, declined, completed or cancelled.",
        ),
    ],
)
class VendorBookingTransactionListView(VendorTransactionListView):
    serializer_class = BookingTransactionSerializer
    allowed_statuses = Booking.Status.values

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()

        queryset = (
            Booking.objects.filter(service__business__vendor=self.request.user)
            .select_related("customer", "service", "service__business")
            .order_by("-created_at", "-booking_id")
        )
        business_id = self.business_id()
        if business_id:
            queryset = queryset.filter(service__business_id=business_id)
        status_value = self.status_value()
        if status_value:
            queryset = queryset.filter(status=status_value)
        return queryset


class VendorDashboardServicesSerializer(rf.Serializer):
    total = rf.IntegerField(help_text="Active services.")


class VendorDashboardBookingsSerializer(rf.Serializer):
    total = rf.IntegerField()
    pending = rf.IntegerField()
    completed = rf.IntegerField()
    revenue = rf.CharField(help_text="Decimal string. Value of completed bookings.")


class VendorDashboardAdoptionsSerializer(rf.Serializer):
    total = rf.IntegerField()
    pending = rf.IntegerField()
    info_requested = rf.IntegerField()
    approved = rf.IntegerField()


class VendorDashboardBreakdownSerializer(rf.Serializer):
    merchandise_sales = rf.CharField(help_text="Decimal string.")
    pet_sales = rf.CharField(help_text="Decimal string.")
    vendor_refunds_confirmed = rf.CharField(help_text="Decimal string.")
    vendor_refunds_required = rf.CharField(help_text="Decimal string.")


class VendorDashboardUnallocatedRefundsSerializer(rf.Serializer):
    amounts_by_currency = rf.DictField(
        child=rf.CharField(), help_text="Currency code to decimal string."
    )
    count_only = rf.IntegerField(
        help_text="Refunds on mixed-vendor checkouts, counted but with no amount."
    )


class VendorDashboardRefundLimitationsSerializer(rf.Serializer):
    cancelled_vendor_orders_excluded = rf.BooleanField()
    payment_level_refunds_not_allocated_to_vendor_orders = rf.BooleanField()
    mixed_vendor_payment_refund_amount_withheld = rf.BooleanField()
    business_scoped_refund_amount_withheld_when_checkout_has_other_businesses = rf.BooleanField()
    unallocated_payment_refunds_informational_only = rf.BooleanField()
    unallocated_payment_refunds_not_subtracted_from_revenue_net = rf.BooleanField()


class VendorDashboardStatsResponse(rf.Serializer):
    currency = rf.CharField()
    total_sales = rf.CharField(help_text="Decimal string.")
    orders = rf.IntegerField()
    revenue_net = rf.CharField(help_text="Decimal string.")
    pending_bookings = rf.IntegerField()
    services = VendorDashboardServicesSerializer()
    bookings = VendorDashboardBookingsSerializer()
    adoptions = VendorDashboardAdoptionsSerializer()
    breakdown = VendorDashboardBreakdownSerializer()
    unallocated_payment_refunds = VendorDashboardUnallocatedRefundsSerializer()
    refund_limitations = VendorDashboardRefundLimitationsSerializer()


@extend_schema(
    tags=["vendor-dashboard"],
    summary="Vendor dashboard statistics",
    description=(
        "Orders counts distinct customer checkouts containing one or more "
        "of this vendor's businesses. Paid merchandise and pet sales only. "
        "Unpaid pet reservations, cancelled vendor orders and bookings are "
        "excluded from revenue_net. VendorOrder refunds are reported "
        "separately and are not subtracted again. Confirmed payment-level "
        "refunds are informational and are never deducted from revenue_net. "
        "Their amounts are shown only when the full checkout is within the "
        "vendor's scope; mixed-vendor checkouts are represented by count only. "
        "The services, bookings and adoptions blocks are separate from sales: "
        "services counts active services; bookings.revenue is the value of "
        "completed bookings (stored price, else the service price), not money "
        "received; adoptions counts applications on this vendor's pets."
    ),
    parameters=[BUSINESS_PARAM],
    responses=VendorDashboardStatsResponse,
)
class VendorDashboardStatsView(APIView):
    permission_classes = (IsVendor,)

    def get_business_id(self):
        raw = self.request.query_params.get("business")
        if not raw:
            return None
        try:
            business_id = uuid.UUID(raw)
        except ValueError:
            raise ValidationError({"business": "Not a valid business id."})
        if not Business.objects.filter(pk=business_id, vendor=self.request.user).exists():
            raise NotFound("Business not found.")
        return business_id

    def get(self, request):
        business_id = self.get_business_id()

        vendor_orders = VendorOrder.objects.filter(
            business__vendor=request.user,
            order__status=Order.Status.PAID,
        ).exclude(status=VendorOrder.Status.CANCELLED)
        if business_id:
            vendor_orders = vendor_orders.filter(business_id=business_id)

        vendor_orders = vendor_orders.filter(
            Q(items__product__isnull=False) | Q(items__pet__isnull=False)
        ).distinct().prefetch_related("items")

        merchandise_sales = Decimal("0.00")
        pet_sales = Decimal("0.00")
        confirmed_vendor_refunds = Decimal("0.00")
        refund_required = Decimal("0.00")

        for vendor_order in vendor_orders:
            for item in vendor_order.items.all():
                subtotal = item.subtotal
                if item.product_id:
                    merchandise_sales += subtotal
                elif item.pet_id:
                    pet_sales += subtotal

        refund_orders = VendorOrder.objects.filter(business__vendor=request.user)
        if business_id:
            refund_orders = refund_orders.filter(business_id=business_id)
        for vendor_order in refund_orders:
            if vendor_order.refund_status == VendorOrder.RefundStatus.REFUNDED:
                confirmed_vendor_refunds += vendor_order.refund_amount
            elif vendor_order.refund_status == VendorOrder.RefundStatus.REQUIRED:
                refund_required += vendor_order.refund_amount

        scoped_vendor_orders = VendorOrder.objects.filter(
            order_id=OuterRef("payment__order_id"),
            business__vendor=request.user,
        )
        outside_refund_scope = VendorOrder.objects.filter(
            order_id=OuterRef("payment__order_id")
        )
        if business_id:
            scoped_vendor_orders = scoped_vendor_orders.filter(business_id=business_id)
            outside_refund_scope = outside_refund_scope.exclude(business_id=business_id)
        else:
            # At the vendor-wide level, the full payment is safe to show only
            # when no other vendor participated in the checkout.
            outside_refund_scope = outside_refund_scope.exclude(
                business__vendor=request.user
            )

        payment_refunds = PaymentRefund.objects.filter(Exists(scoped_vendor_orders))
        count_only_payment_refunds = payment_refunds.filter(
            Exists(outside_refund_scope)
        ).count()
        safe_payment_refunds = payment_refunds.filter(~Exists(outside_refund_scope))
        unallocated_payment_refunds = {
            row["currency"]: str(row["amount"].quantize(Decimal("0.01")))
            for row in safe_payment_refunds.order_by()
            .values("currency")
            .annotate(amount=Sum("amount"))
        }

        total_sales = (merchandise_sales + pet_sales).quantize(Decimal("0.01"))
        confirmed_vendor_refunds = confirmed_vendor_refunds.quantize(Decimal("0.01"))
        refund_required = refund_required.quantize(Decimal("0.01"))
        # Cancelled VendorOrders are already excluded from total_sales. Their
        # refund amounts are reported separately; subtracting them again from
        # total_sales would double-count the cancellation.
        revenue_net = total_sales

        bookings = Booking.objects.filter(
            service__business__vendor=request.user,
            status=Booking.Status.PENDING,
        )
        if business_id:
            bookings = bookings.filter(service__business_id=business_id)

        services_scope = Service.objects.filter(
            business__vendor=request.user, is_active=True
        )
        all_bookings = Booking.objects.filter(
            service__business__vendor=request.user
        )
        adoption_applications = AdoptionApplication.objects.filter(
            pet__business__vendor=request.user
        )
        if business_id:
            services_scope = services_scope.filter(business_id=business_id)
            all_bookings = all_bookings.filter(service__business_id=business_id)
            adoption_applications = adoption_applications.filter(
                pet__business_id=business_id
            )

        # A booking made on its own has no stored price, so fall back to the
        # service's current price for those rows.
        booking_price = Coalesce(
            "price",
            "service__price",
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )
        booking_stats = all_bookings.aggregate(
            total=Count("pk"),
            pending=Count("pk", filter=Q(status=Booking.Status.PENDING)),
            completed=Count("pk", filter=Q(status=Booking.Status.COMPLETED)),
            revenue=Sum(
                booking_price, filter=Q(status=Booking.Status.COMPLETED)
            ),
        )
        adoption_stats = adoption_applications.aggregate(
            total=Count("pk"),
            pending=Count(
                "pk", filter=Q(status=AdoptionApplication.Status.PENDING)
            ),
            info_requested=Count(
                "pk", filter=Q(status=AdoptionApplication.Status.INFO_REQUESTED)
            ),
            approved=Count(
                "pk", filter=Q(status=AdoptionApplication.Status.APPROVED)
            ),
        )
        booking_revenue = (booking_stats["revenue"] or Decimal("0.00")).quantize(
            Decimal("0.01")
        )

        return Response({
            "currency": settings.PAYMENT_CURRENCY,
            "total_sales": str(total_sales),
            "orders": vendor_orders.values("order_id").distinct().count(),
            "revenue_net": str(revenue_net),
            "pending_bookings": bookings.count(),
            "services": {"total": services_scope.count()},
            "bookings": {
                "total": booking_stats["total"],
                "pending": booking_stats["pending"],
                "completed": booking_stats["completed"],
                "revenue": str(booking_revenue),
            },
            "adoptions": {
                "total": adoption_stats["total"],
                "pending": adoption_stats["pending"],
                "info_requested": adoption_stats["info_requested"],
                "approved": adoption_stats["approved"],
            },
            "breakdown": {
                "merchandise_sales": str(merchandise_sales.quantize(Decimal("0.01"))),
                "pet_sales": str(pet_sales.quantize(Decimal("0.01"))),
                "vendor_refunds_confirmed": str(confirmed_vendor_refunds),
                "vendor_refunds_required": str(refund_required),
            },
            "unallocated_payment_refunds": {
                "amounts_by_currency": unallocated_payment_refunds,
                "count_only": count_only_payment_refunds,
            },
            "refund_limitations": {
                "cancelled_vendor_orders_excluded": True,
                "payment_level_refunds_not_allocated_to_vendor_orders": True,
                "mixed_vendor_payment_refund_amount_withheld": True,
                "business_scoped_refund_amount_withheld_when_checkout_has_other_businesses": True,
                "unallocated_payment_refunds_informational_only": True,
                "unallocated_payment_refunds_not_subtracted_from_revenue_net": True,
            },
        })
