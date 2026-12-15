import uuid
from collections import defaultdict
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import (
    DecimalField,
    Exists,
    ExpressionWrapper,
    F,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)

from accounts.models import User
from bookings.models import Booking
from notification.services import after_commit
from orders.models import Order, OrderItem, VendorOrder
from orders.services import cancel_unpaid_order, expire_overdue_orders, mark_paid

from .gateways import GatewayError, get_gateway
from .methods import PAYMENT_METHODS, is_available
from .models import BookingPayment, Payment
from .notifications import notify_payment_failed, notify_payment_needs_refund


class PaymentGatewayUnavailable(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = "The payment service is unavailable. Please try again."
    default_code = "gateway_unavailable"


class PaymentMethodUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "payment_method_unavailable"
    default_detail = "This payment method is currently unavailable."

    def __init__(self, label):
        super().__init__(
            {
                "detail": f"{label} is currently unavailable. It will be available soon.",
                "code": self.default_code,
            }
        )


def start_payment(customer, order_id, method):
    """Start the payment for a customer's order and return the Payment.

    The amount always comes from the order, never from the request. Calling
    this twice for the same order returns the payment already started.
    """
    if customer.role != User.Role.CUSTOMER:
        raise PermissionDenied("Only customers can pay for orders.")

    if method not in PAYMENT_METHODS:
        raise ValidationError({"method": "Choose a supported payment method."})

    if not is_available(method):
        raise PaymentMethodUnavailable(PAYMENT_METHODS[method])

    # An order past its window must be refused here, not paid.
    expire_overdue_orders()

    with transaction.atomic():
        order = (Order.objects.select_for_update().filter(pk=order_id, customer=customer).first())
        if order is None:
            raise NotFound("Order not found.")

        if order.status != Order.Status.PENDING_PAYMENT:
            raise ValidationError({"order": "This order is not waiting for payment."})

        existing = Payment.objects.filter(order=order).first()
        if existing is not None:
            return existing

        payment = Payment.objects.create(
            order=order,
            method=method,
            amount=order.total_amount,
            currency=settings.PAYMENT_CURRENCY,
            gateway_reference=f"PAW-{order.pk}-{uuid.uuid4().hex[:8]}",
        )

        try:
            result = get_gateway().create_payment(payment, order)
        except GatewayError as exc:
            # Raising rolls back the Payment row, so a failed start leaves nothing behind.
            raise PaymentGatewayUnavailable() from exc

        payment.gateway_transaction_id = result.transaction_id
        payment.payment_url = result.payment_url
        payment.save(
            update_fields=["gateway_transaction_id", "payment_url", "updated_at"]
        )
        return payment


def process_gateway_event(event):
    """Apply a verified gateway result to the payment and its order.
    Safe to call many times with the same event: a payment that has already
    been settled is returned unchanged."""
    if event.reference.startswith(BOOKING_REFERENCE_PREFIX):
        return process_booking_gateway_event(event)

    with transaction.atomic():
        payment = (Payment.objects.select_for_update(of=("self",)).filter(gateway_reference=event.reference).first())
        if payment is None:
            raise NotFound("Unknown payment reference.")

        if payment.status != Payment.Status.PENDING:
            return payment

        if event.transaction_id:
            payment.gateway_transaction_id = event.transaction_id
        payment.gateway_payload = event.payload

        if not event.succeeded:
            payment.status = Payment.Status.FAILED
            payment.failure_reason = event.failure_reason[:255]
            payment.save()
            cancel_unpaid_order(payment.order_id)
            after_commit(lambda: notify_payment_failed(payment.order_id))
            return payment

        if event.amount != payment.amount or event.currency != payment.currency:
            payment.status = Payment.Status.REFUND_REQUIRED
            payment.failure_reason = "The amount paid did not match the order total."
            payment.save()
            cancel_unpaid_order(payment.order_id)
            after_commit(lambda: notify_payment_needs_refund(payment.pk))
            return payment

        try:
            mark_paid(payment.order_id)
        except ValidationError:
            payment.status = Payment.Status.REFUND_REQUIRED
            payment.failure_reason = ("Payment arrived after the order was cancelled or expired.")
            after_commit(lambda: notify_payment_needs_refund(payment.pk))
        else:
            payment.status = Payment.Status.PAID
            payment.paid_at = timezone.now()

        payment.save()
        
        return payment
    

BOOKING_REFERENCE_PREFIX = "PAW-BK-"


def start_booking_payment(customer, booking_id, method):
    """Start the payment for a customer's accepted online booking.

    The amount always comes from the booking, never from the request. Calling
    this twice returns the payment already started.
    """
    if customer.role != User.Role.CUSTOMER:
        raise PermissionDenied("Only customers can pay for bookings.")

    if method not in PAYMENT_METHODS:
        raise ValidationError({"method": "Choose a supported payment method."})

    if not is_available(method):
        raise PaymentMethodUnavailable(PAYMENT_METHODS[method])

    with transaction.atomic():
        booking = (
            Booking.objects.select_for_update()
            .select_related("customer")
            .filter(pk=booking_id, customer=customer)
            .first()
        )
        if booking is None:
            raise NotFound("Booking not found.")

        if not booking.can_pay:
            raise ValidationError({"booking": "This booking cannot be paid right now."})

        if booking.price is None or booking.price <= 0:
            raise ValidationError({"booking": "This booking has no price to pay."})

        existing = booking.payments.filter(status=BookingPayment.Status.PENDING).first()
        if existing is not None:
            return existing

        payment = BookingPayment.objects.create(
            booking=booking,
            method=method,
            amount=booking.price,
            currency=settings.PAYMENT_CURRENCY,
            gateway_reference=f"{BOOKING_REFERENCE_PREFIX}{booking.pk}-{uuid.uuid4().hex[:8]}",
        )

        try:
            result = get_gateway().create_booking_payment(payment, booking)
        except GatewayError as exc:
            # Raising rolls back the payment row, so a failed start leaves nothing behind.
            raise PaymentGatewayUnavailable() from exc

        payment.gateway_transaction_id = result.transaction_id
        payment.payment_url = result.payment_url
        payment.save(
            update_fields=["gateway_transaction_id", "payment_url", "updated_at"]
        )
        return payment


def process_booking_gateway_event(event):
    """Apply a verified gateway result to a booking payment and its booking.

    Safe to call many times with the same event: a payment that has already
    been settled is returned unchanged.
    """
    with transaction.atomic():
        payment = (
            BookingPayment.objects.select_for_update(of=("self",))
            .filter(gateway_reference=event.reference)
            .first()
        )
        if payment is None:
            raise NotFound("Unknown payment reference.")

        if payment.status != BookingPayment.Status.PENDING:
            return payment

        if event.transaction_id:
            payment.gateway_transaction_id = event.transaction_id
        payment.gateway_payload = event.payload

        if not event.succeeded:
            payment.status = BookingPayment.Status.FAILED
            payment.failure_reason = event.failure_reason[:255]
            payment.save()
            return payment

        if event.amount != payment.amount or event.currency != payment.currency:
            payment.status = BookingPayment.Status.REFUND_REQUIRED
            payment.failure_reason = "The amount paid did not match the booking price."
            payment.save()
            return payment

        booking = Booking.objects.select_for_update().get(pk=payment.booking_id)
        if (
            booking.status == Booking.Status.ACCEPTED
            and booking.payment_status == Booking.PaymentStatus.UNPAID
        ):
            booking.payment_status = Booking.PaymentStatus.PAID
            booking.save(update_fields=["payment_status", "updated_at"])
            payment.status = BookingPayment.Status.PAID
            payment.paid_at = timezone.now()
        else:
            payment.status = BookingPayment.Status.REFUND_REQUIRED
            payment.failure_reason = "Payment arrived after the booking was cancelled or changed."

        payment.save()
        return payment


MONEY = DecimalField(max_digits=14, decimal_places=2)
LINE = ExpressionWrapper(F("unit_price") * F("quantity"), output_field=MONEY)
ZERO = Decimal("0.00")


def completed_payments():
    """Payments that went through. Pending, failed and refund cases are left out."""
    return (
        Payment.objects.filter(status=Payment.Status.PAID)
        .select_related("order")
        .order_by(F("paid_at").desc(nulls_last=True), "-id")
    )


def customer_payments(customer):
    return completed_payments().filter(order__customer=customer)


def admin_payments(*, date_from=None, date_to=None, method="", search=""):
    queryset = completed_payments().select_related("order__customer")
    if date_from:
        queryset = queryset.filter(paid_at__date__gte=date_from)
    if date_to:
        queryset = queryset.filter(paid_at__date__lte=date_to)
    if method:
        queryset = queryset.filter(method__iexact=method)

    search = search.strip()
    if search:
        match = Q(gateway_reference__icontains=search) | Q(
            order__customer__email__icontains=search
        )
        if search.isdigit():
            match |= Q(order_id=int(search))
        queryset = queryset.filter(match)
    return queryset


def vendor_payments(vendor):
    """Completed payments for orders that include this vendor's items.

    One order can hold items from several vendors, so `vendor_amount` is only
    this vendor's share (cancelled vendor orders are not counted).
    """
    mine = VendorOrder.objects.filter(order=OuterRef("order_id"), business__vendor=vendor)
    share = (
        OrderItem.objects.filter(
            vendor_order__order_id=OuterRef("order_id"),
            vendor_order__business__vendor=vendor,
        )
        .exclude(vendor_order__status=VendorOrder.Status.CANCELLED)
        .order_by()
        .values("vendor_order__order_id")
        .annotate(total=Sum(LINE))
        .values("total")
    )
    return completed_payments().filter(Exists(mine)).annotate(
        vendor_amount=Coalesce(
            Subquery(share, output_field=MONEY), Value(ZERO), output_field=MONEY
        )
    )


def vendor_payment_items(vendor, order_ids):
    """This vendor's items for a page of orders, in one query (no N+1)."""
    rows = (
        OrderItem.objects.filter(
            vendor_order__order_id__in=order_ids,
            vendor_order__business__vendor=vendor,
        )
        .select_related("product", "pet", "vendor_order__business")
        .order_by("id")
    )
    grouped = defaultdict(list)
    for item in rows:
        target = item.product or item.pet
        grouped[item.vendor_order.order_id].append(
            {
                "kind": "product" if item.product_id else "pet",
                "item_id": item.product_id or item.pet_id,
                "name": target.name if target else "",
                "business": item.vendor_order.business.name,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
                "line_total": str((item.unit_price * item.quantity).quantize(Decimal("0.01"))),
                "vendor_order_id": item.vendor_order_id,
                "vendor_order_status": item.vendor_order.status,
            }
        )
    return grouped
