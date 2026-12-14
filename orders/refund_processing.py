"""Recording that an approved refund was paid back to the customer.

The admin sends the money from the gateway's own dashboard, then records it
here with the gateway's reference. Only then is the vendor's wallet reduced.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from audit.services import record as record_audit
from wallets.models import WalletEntry

from .models import RefundRequest
from .refund_notifications import notify_processed
from .refund_review import _details, _lock, _require

Status = RefundRequest.Status
TWO_PLACES = Decimal("0.01")


def wallet_deduction(refund, earning):
    """The vendor's share of a refund: its amount times the earning's net/gross.

    With no commission that is the full amount. When a commission was taken,
    the vendor loses only their net share of the refunded money.
    """
    return (refund.amount * earning.net_amount / earning.gross_amount).quantize(
        TWO_PLACES, rounding=ROUND_HALF_UP
    )


def process_refund_request(refund_id, admin, gateway_reference):
    """Mark an approved refund as paid back and take it from the vendor's wallet."""
    reference = (gateway_reference or "").strip()
    if not reference:
        raise ValidationError(
            {"gateway_reference": "Enter the reference of the refund payment."}
        )

    with transaction.atomic():
        refund = _lock(refund_id)
        _require(refund, (Status.APPROVED,), "marked as paid back")

        vendor_order = refund.vendor_order
        earning = (
            WalletEntry.objects.filter(
                vendor_order=vendor_order, entry_type=WalletEntry.Type.EARNING
            )
            .exclude(status=WalletEntry.Status.VOIDED)
            .first()
        )
        if earning is None or earning.gross_amount <= 0:
            raise ValidationError(
                "This order has no earnings recorded in the vendor's wallet, "
                "so the refund cannot be taken from it. Run the wallet "
                "backfill first."
            )
        deduction = wallet_deduction(refund, earning)

        refund.status = Status.PROCESSED
        refund.processed_by = admin
        refund.processed_at = timezone.now()
        refund.gateway_reference = reference
        try:
            with transaction.atomic():
                refund.save(
                    update_fields=[
                        "status",
                        "processed_by",
                        "processed_at",
                        "gateway_reference",
                        "updated_at",
                    ]
                )
        except IntegrityError:
            raise ValidationError(
                {"gateway_reference": "This refund reference was already recorded."}
            )

        WalletEntry.objects.create(
            vendor_id=vendor_order.business.vendor_id,
            business=vendor_order.business,
            vendor_order=vendor_order,
            refund_request=refund,
            entry_type=WalletEntry.Type.REFUND_DEDUCTION,
            status=WalletEntry.Status.AVAILABLE,
            net_amount=-deduction,
            description=(
                f"Refund #{refund.pk} on order #{vendor_order.order_id}"
            ),
        )
        record_audit(
            actor=admin,
            action="refund_request.processed",
            target=refund,
            details=_details(
                refund,
                gateway_reference=reference,
                wallet_deduction=str(deduction),
            ),
        )
        notify_processed(refund, deduction)
    return refund
