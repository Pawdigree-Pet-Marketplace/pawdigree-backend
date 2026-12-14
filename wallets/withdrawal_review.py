from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from audit.services import record as record_audit

from .models import WalletEntry, Withdrawal
from .withdrawal_notifications import notify_approved, notify_paid, notify_rejected

Status = Withdrawal.Status


def _lock(withdrawal_id):
    """Load the withdrawal and lock its row until the transaction ends."""
    withdrawal = Withdrawal.objects.select_for_update().filter(pk=withdrawal_id).first()
    if withdrawal is None:
        raise NotFound("Withdrawal not found.")
    return withdrawal


def _require(withdrawal, allowed, action):
    if withdrawal.status not in allowed:
        raise ValidationError(
            f"A withdrawal that is {withdrawal.get_status_display().lower()} "
            f"cannot be {action}."
        )


def _details(withdrawal, **extra):
    """Audit details. Never includes account numbers."""
    return {
        "amount": str(withdrawal.amount),
        "business": str(withdrawal.business_id),
        **extra,
    }


def approve_withdrawal(withdrawal_id, admin):
    with transaction.atomic():
        withdrawal = _lock(withdrawal_id)
        _require(withdrawal, (Status.REQUESTED,), "approved")

        withdrawal.status = Status.APPROVED
        withdrawal.reviewed_by = admin
        withdrawal.reviewed_at = timezone.now()
        withdrawal.save(
            update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"]
        )
        record_audit(
            actor=admin,
            action="withdrawal.approved",
            target=withdrawal,
            details=_details(withdrawal),
        )
        notify_approved(withdrawal)
    return withdrawal


def reject_withdrawal(withdrawal_id, admin, reason):
    """Reject a request and give the reserved money back to the wallet."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError(
            {"reason": "Give a reason for rejecting this withdrawal."}
        )

    with transaction.atomic():
        withdrawal = _lock(withdrawal_id)
        _require(withdrawal, (Status.REQUESTED, Status.APPROVED), "rejected")

        withdrawal.status = Status.REJECTED
        withdrawal.reviewed_by = admin
        withdrawal.reviewed_at = timezone.now()
        withdrawal.rejection_reason = reason
        withdrawal.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "rejection_reason",
                "updated_at",
            ]
        )
        WalletEntry.objects.create(
            vendor_id=withdrawal.vendor_id,
            business_id=withdrawal.business_id,
            withdrawal=withdrawal,
            entry_type=WalletEntry.Type.WITHDRAWAL,
            status=WalletEntry.Status.AVAILABLE,
            net_amount=withdrawal.amount,
            description=f"Withdrawal #{withdrawal.pk} rejected, money returned",
        )
        record_audit(
            actor=admin,
            action="withdrawal.rejected",
            target=withdrawal,
            details=_details(withdrawal, reason=reason),
        )
        notify_rejected(withdrawal)
    return withdrawal


def mark_withdrawal_paid(withdrawal_id, admin, transfer_reference):
    """Record that the money was sent. The reservation row already took it out."""
    reference = (transfer_reference or "").strip()
    if not reference:
        raise ValidationError(
            {"transfer_reference": "Enter the transfer reference."}
        )

    with transaction.atomic():
        withdrawal = _lock(withdrawal_id)
        _require(withdrawal, (Status.APPROVED,), "marked as paid")

        withdrawal.status = Status.PAID
        withdrawal.transfer_reference = reference
        withdrawal.paid_at = timezone.now()
        withdrawal.save(
            update_fields=["status", "transfer_reference", "paid_at", "updated_at"]
        )
        record_audit(
            actor=admin,
            action="withdrawal.paid",
            target=withdrawal,
            details=_details(withdrawal, transfer_reference=reference),
        )
        notify_paid(withdrawal)
    return withdrawal
