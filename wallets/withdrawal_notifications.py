from notification.models import Notification
from notification.services import after_commit, create_notification, notify_admins

T = Notification.Type


def _money(withdrawal):
    return f"{withdrawal.currency} {withdrawal.amount:,.0f}"


def _tell_vendor(withdrawal, notification_type, message, event):
    after_commit(
        lambda: create_notification(
            withdrawal.vendor,
            notification_type,
            message,
            reference_type="withdrawal",
            reference_id=withdrawal.pk,
            business=withdrawal.business_id,
            event_key=f"withdrawal:{withdrawal.pk}:{event}",
        )
    )


def notify_requested(withdrawal):
    message = (
        f"{withdrawal.business.name} requested a withdrawal of {_money(withdrawal)}."
    )
    after_commit(
        lambda: notify_admins(
            T.WITHDRAWAL_REQUESTED,
            message,
            reference_type="withdrawal",
            reference_id=withdrawal.pk,
            event_key=f"withdrawal:{withdrawal.pk}:requested",
        )
    )


def notify_approved(withdrawal):
    message = (
        f"Your withdrawal of {_money(withdrawal)} from {withdrawal.business.name} "
        "was approved. Payment will follow."
    )
    _tell_vendor(withdrawal, T.WITHDRAWAL_APPROVED, message, "approved")


def notify_rejected(withdrawal):
    message = (
        f"Your withdrawal of {_money(withdrawal)} from {withdrawal.business.name} "
        f"was rejected: {withdrawal.rejection_reason} "
        "The money is back in your wallet."
    )
    _tell_vendor(withdrawal, T.WITHDRAWAL_REJECTED, message, "rejected")


def notify_paid(withdrawal):
    message = (
        f"Your withdrawal of {_money(withdrawal)} from {withdrawal.business.name} "
        f"has been paid. Reference: {withdrawal.transfer_reference}."
    )
    _tell_vendor(withdrawal, T.WITHDRAWAL_PAID, message, "paid")
