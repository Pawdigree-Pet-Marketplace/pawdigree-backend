"""Admin review of customer refund requests. Moves no money."""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from audit.services import record as record_audit

from .models import RefundRequest
from .refund_notifications import notify_approved, notify_rejected

Status = RefundRequest.Status


def _lock(refund_id):
    """Load the request and lock its row until the transaction ends."""
    refund = (
        RefundRequest.objects.select_for_update(of=("self",))
        .select_related("vendor_order__business", "customer")
        .filter(pk=refund_id)
        .first()
    )
    if refund is None:
        raise NotFound("Refund request not found.")
    return refund


def _require(refund, allowed, action):
    if refund.status not in allowed:
        raise ValidationError(
            f"A refund request that is {refund.get_status_display().lower()} "
            f"cannot be {action}."
        )


def _details(refund, **extra):
    return {
        "amount": str(refund.amount),
        "vendor_order": str(refund.vendor_order_id),
        "business": str(refund.vendor_order.business_id),
        **extra,
    }


def approve_refund_request(refund_id, admin):
    with transaction.atomic():
        refund = _lock(refund_id)
        _require(refund, (Status.REQUESTED,), "approved")

        refund.status = Status.APPROVED
        refund.reviewed_by = admin
        refund.reviewed_at = timezone.now()
        refund.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"]
        )
        record_audit(
            actor=admin,
            action="refund_request.approved",
            target=refund,
            details=_details(refund),
        )
        notify_approved(refund)
    return refund


def reject_refund_request(refund_id, admin, reason):
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError(
            {"reason": "Give a reason for rejecting this refund request."}
        )

    with transaction.atomic():
        refund = _lock(refund_id)
        _require(refund, (Status.REQUESTED, Status.APPROVED), "rejected")

        refund.status = Status.REJECTED
        refund.reviewed_by = admin
        refund.reviewed_at = timezone.now()
        refund.rejection_reason = reason
        refund.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "rejection_reason",
                "updated_at",
            ]
        )
        record_audit(
            actor=admin,
            action="refund_request.rejected",
            target=refund,
            details=_details(refund, reason=reason),
        )
        notify_rejected(refund)
    return refund
