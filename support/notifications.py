from accounts.models import User
from notification.models import Notification
from notification.services import create_notification

T = Notification.Type
_ADMIN_ROLES = (User.Role.ADMIN, User.Role.SYSTEM_ADMIN)


def _active_admins():
    """Active ADMIN and SYSTEM_ADMIN users only — no is_staff fallback."""
    return User.objects.filter(
        role__in=_ADMIN_ROLES,
        is_active=True,
        status=User.AccountStatus.ACTIVE,
    )


def _ref(support_request):
    return {
        "reference_type": "support_request",
        "reference_id": str(support_request.request_id),
    }


# ---------------------------------------------------------------------------
# New support request
# ---------------------------------------------------------------------------

def notify_new_support_request(support_request):
    """Notify all active admins that a new support request has been submitted."""
    msg = (
        f"New support request {support_request.ticket_reference}: "
        f"{support_request.subject}"
    )
    for admin in _active_admins():
        create_notification(
            admin,
            T.SUPPORT_REQUEST_NEW,
            msg,
            event_key=f"support.new:{support_request.request_id}",
            **_ref(support_request),
        )


# ---------------------------------------------------------------------------
# Requester sends a message
# ---------------------------------------------------------------------------

def notify_requester_message(support_request):
    """Notify the assigned admin (or all active admins if unassigned)."""
    msg = (
        f"New message on {support_request.ticket_reference}: "
        f"{support_request.subject}"
    )
    assigned = support_request.assigned_to
    if assigned is not None and assigned.is_active and assigned.status == User.AccountStatus.ACTIVE:
        recipients = [assigned]
    else:
        recipients = list(_active_admins())

    for admin in recipients:
        create_notification(
            admin,
            T.SUPPORT_MESSAGE,
            msg,
            **_ref(support_request),
        )


# ---------------------------------------------------------------------------
# Admin sends a message
# ---------------------------------------------------------------------------

def notify_admin_message(support_request):
    """Notify the requester that an admin has replied."""
    create_notification(
        support_request.requester,
        T.SUPPORT_MESSAGE,
        f"Support team replied to {support_request.ticket_reference}: "
        f"{support_request.subject}",
        **_ref(support_request),
    )


# ---------------------------------------------------------------------------
# Assignment
# ---------------------------------------------------------------------------

def notify_assignment(support_request, assigned_to):
    """Notify the newly assigned admin. No-op for unassignment."""
    if assigned_to is None:
        return
    if not (assigned_to.is_active and assigned_to.status == User.AccountStatus.ACTIVE):
        return
    create_notification(
        assigned_to,
        T.SUPPORT_ASSIGNED,
        f"You have been assigned support request {support_request.ticket_reference}: "
        f"{support_request.subject}",
        **_ref(support_request),
    )


# ---------------------------------------------------------------------------
# Status change
# ---------------------------------------------------------------------------

def notify_status_change(support_request, new_status):
    """Notify the requester of a meaningful status change."""
    labels = {
        "IN_PROGRESS": "is now being reviewed",
        "RESOLVED": "has been resolved",
        "CLOSED": "has been closed",
    }
    label = labels.get(new_status)
    if label is None:
        return
    create_notification(
        support_request.requester,
        T.SUPPORT_STATUS,
        f"Your support request {support_request.ticket_reference} {label}.",
        **_ref(support_request),
    )
