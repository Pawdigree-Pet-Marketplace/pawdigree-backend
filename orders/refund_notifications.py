from django.conf import settings

from notification.models import Notification
from notification.services import after_commit, create_notification, notify_admins

T = Notification.Type


def _money(refund):
    return f"{settings.PAYMENT_CURRENCY} {refund.amount:,.0f}"


def _order_label(refund):
    vendor_order = refund.vendor_order
    return f"order #{vendor_order.order_id} from {vendor_order.business.name}"


def notify_requested(refund):
    message = (
        f"A customer asked for a refund of {_money(refund)} "
        f"on {_order_label(refund)}."
    )
    after_commit(
        lambda: notify_admins(
            T.REFUND_REQUEST_NEW,
            message,
            reference_type="refund_request",
            reference_id=refund.pk,
            event_key=f"refund_request:{refund.pk}:requested",
        )
    )


def _tell_customer(refund, notification_type, message, event):
    after_commit(
        lambda: create_notification(
            refund.customer,
            notification_type,
            message,
            reference_type="refund_request",
            reference_id=refund.pk,
            event_key=f"refund_request:{refund.pk}:{event}",
        )
    )


def notify_approved(refund):
    message = (
        f"Your refund request of {_money(refund)} on {_order_label(refund)} "
        "was approved. The refund will be paid back to you."
    )
    _tell_customer(refund, T.REFUND_REQUEST_APPROVED, message, "approved")


def notify_rejected(refund):
    message = (
        f"Your refund request of {_money(refund)} on {_order_label(refund)} "
        f"was not approved: {refund.rejection_reason}"
    )
    _tell_customer(refund, T.REFUND_REQUEST_REJECTED, message, "rejected")
