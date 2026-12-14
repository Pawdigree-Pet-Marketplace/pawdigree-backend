"""Customer refund requests for delivered vendor orders.

A request moves no money. Admin review and the wallet deduction come later.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from .models import RefundRequest, RefundSettings, VendorOrder
from .refund_notifications import notify_requested

CENT = Decimal("0.01")


def vendor_order_total(vendor_order):
    return sum(
        (item.unit_price * item.quantity for item in vendor_order.items.all()),
        Decimal("0.00"),
    )


def refundable_amount(vendor_order):
    """The total of the vendor order minus refunds already paid back."""
    processed = sum(
        (
            request.amount
            for request in vendor_order.refund_requests.filter(
                status=RefundRequest.Status.PROCESSED
            )
        ),
        Decimal("0.00"),
    )
    return vendor_order_total(vendor_order) - processed


def delivered_at(vendor_order):
    event = (
        vendor_order.status_events.filter(to_status=VendorOrder.Status.DELIVERED)
        .order_by("-created_at", "-id")
        .first()
    )
    return event.created_at if event else None


def create_refund_request(customer, vendor_order_id, reason, description, amount=None):
    """Create a REQUESTED refund request, or raise a ValidationError."""
    with transaction.atomic():
        vendor_order = (
            VendorOrder.objects.select_related("order")
            .select_for_update(of=("self",))
            .filter(pk=vendor_order_id, order__customer=customer)
            .first()
        )
        if vendor_order is None:
            raise NotFound("Order not found.")

        if vendor_order.status != VendorOrder.Status.DELIVERED:
            raise ValidationError(
                "A refund can only be requested after the order is delivered."
            )

        settings_row = RefundSettings.load()
        if settings_row.return_window_days == 0:
            raise ValidationError("Refund requests are not open right now.")

        if not settings_row.allow_pet_refunds and vendor_order.items.filter(
            pet__isnull=False
        ).exists():
            raise ValidationError(
                "Refunds are not available for orders that contain a pet."
            )

        delivered = delivered_at(vendor_order)
        if delivered is None:
            raise ValidationError("The delivery time of this order is not recorded.")
        deadline = delivered + timedelta(days=settings_row.return_window_days)
        if timezone.now() > deadline:
            raise ValidationError("The refund window for this order has closed.")

        if vendor_order.refund_requests.filter(
            status__in=(
                RefundRequest.Status.REQUESTED,
                RefundRequest.Status.APPROVED,
            )
        ).exists():
            raise ValidationError(
                "There is already an open refund request for this order."
            )

        remaining = refundable_amount(vendor_order)
        if remaining <= 0:
            raise ValidationError("This order has nothing left to refund.")

        if amount is None:
            amount = remaining
        amount = Decimal(amount).quantize(CENT)
        if amount <= 0 or amount > remaining:
            raise ValidationError(
                {"amount": f"Must be more than 0 and at most {remaining}."}
            )

        try:
            refund = RefundRequest.objects.create(
                vendor_order=vendor_order,
                customer=customer,
                reason=reason,
                description=description,
                amount=amount,
            )
        except IntegrityError:
            raise ValidationError(
                "There is already an open refund request for this order."
            ) from None

        notify_requested(refund)
        return refund
