import secrets
import string

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from accounts.models import User
from audit.services import record as audit_record
from common.validators import validate_description_length
from notification.services import after_commit

from .models import (
    CUSTOMER_CATEGORIES,
    VENDOR_CATEGORIES,
    SupportMessage,
    SupportRequest,
)
from .notifications import (
    notify_admin_message,
    notify_assignment,
    notify_new_support_request,
    notify_requester_message,
    notify_status_change,
)

TICKET_REFERENCE_ALPHABET = string.ascii_uppercase + string.digits
TICKET_REFERENCE_LENGTH = 6
TICKET_REFERENCE_ATTEMPTS = 10
MAX_SUPPORT_MESSAGE_LENGTH = 2000

REQUESTER_CATEGORIES = {
    User.Role.CUSTOMER: (
        SupportRequest.RequesterType.CUSTOMER,
        CUSTOMER_CATEGORIES,
    ),
    User.Role.VENDOR: (
        SupportRequest.RequesterType.VENDOR,
        VENDOR_CATEGORIES,
    ),
}

ADMIN_ROLES = (User.Role.ADMIN, User.Role.SYSTEM_ADMIN)

ADMIN_STATUS_TRANSITIONS = {
    SupportRequest.Status.OPEN: (
        SupportRequest.Status.IN_PROGRESS,
        SupportRequest.Status.RESOLVED,
    ),
    SupportRequest.Status.IN_PROGRESS: (SupportRequest.Status.RESOLVED,),
    SupportRequest.Status.RESOLVED: (SupportRequest.Status.CLOSED,),
    SupportRequest.Status.CLOSED: (),
}


def _new_ticket_reference():
    suffix = "".join(
        secrets.choice(TICKET_REFERENCE_ALPHABET)
        for _ in range(TICKET_REFERENCE_LENGTH)
    )
    return f"SUP-{suffix}"


def _is_active_admin(user):
    return (
        user.role in ADMIN_ROLES
        and user.is_active
        and user.status == User.AccountStatus.ACTIVE
    )


def _require_active_admin(user):
    if not _is_active_admin(user):
        raise PermissionDenied("Only active administrators can manage support requests.")


def _locked_request(request_id):
    try:
        return SupportRequest.objects.select_for_update().get(pk=request_id)
    except SupportRequest.DoesNotExist:
        raise NotFound("Support request not found.")


def create_support_request(*, requester, category, subject, description):
    category = str(category)
    requester_configuration = REQUESTER_CATEGORIES.get(requester.role)
    if requester_configuration is None:
        raise PermissionDenied("Only customers and vendors can submit support requests.")
    if not requester.is_active or requester.status != User.AccountStatus.ACTIVE:
        raise PermissionDenied("Inactive accounts cannot submit support requests.")

    requester_type, allowed_categories = requester_configuration
    if category not in allowed_categories:
        raise ValidationError({"category": "Category is not valid for this requester type."})

    subject = (subject or "").strip()
    description = (description or "").strip()
    if not subject:
        raise ValidationError({"subject": "A subject is required."})
    if not description:
        raise ValidationError({"description": "A description is required."})
    try:
        validate_description_length(description)
    except DjangoValidationError as error:
        raise ValidationError({"description": error.messages}) from error

    for _attempt in range(TICKET_REFERENCE_ATTEMPTS):
        ticket_reference = _new_ticket_reference()
        support_request = SupportRequest(
            ticket_reference=ticket_reference,
            requester=requester,
            requester_type=requester_type,
            category=category,
            subject=subject,
            description=description,
            status=SupportRequest.Status.OPEN,
        )
        try:
            with transaction.atomic():
                support_request.full_clean(exclude=("ticket_reference",))
                support_request.save(force_insert=True)
                audit_record(
                    actor=requester,
                    action="support.request.created",
                    target=support_request,
                    details={
                        "ticket_reference": ticket_reference,
                        "requester_type": requester_type,
                        "category": category,
                    },
                )
            after_commit(lambda sr=support_request: notify_new_support_request(sr))
            return support_request
        except IntegrityError:
            if SupportRequest.objects.filter(
                ticket_reference=ticket_reference
            ).exists():
                continue
            raise

    raise ValidationError({
        "ticket_reference": "Could not allocate a unique ticket reference. Try again."
    })


def assign_support_request(*, request_id, actor, assigned_to):
    _require_active_admin(actor)
    if assigned_to is not None and not _is_active_admin(assigned_to):
        raise ValidationError({
            "assigned_to": "Assignee must be an active ADMIN or SYSTEM_ADMIN."
        })

    with transaction.atomic():
        support_request = _locked_request(request_id)
        previous_assignee_id = support_request.assigned_to_id
        new_assignee_id = getattr(assigned_to, "pk", None)
        if previous_assignee_id == new_assignee_id:
            return support_request
        support_request.assigned_to = assigned_to
        support_request.save(update_fields=("assigned_to", "updated_at"))
        audit_record(
            actor=actor,
            action="support.request.assigned" if assigned_to else "support.request.unassigned",
            target=support_request,
            details={
                "ticket_reference": support_request.ticket_reference,
                "assigned_to_id": new_assignee_id,
                "previous_assignee_id": previous_assignee_id,
            },
        )

    after_commit(lambda sr=support_request, at=assigned_to: notify_assignment(sr, at))
    return support_request


def change_support_request_status(*, request_id, actor, new_status):
    _require_active_admin(actor)
    new_status = str(new_status)
    if new_status not in SupportRequest.Status.values:
        raise ValidationError({"status": "Not a valid support request status."})

    with transaction.atomic():
        support_request = _locked_request(request_id)
        if new_status == support_request.status:
            return support_request
        if new_status not in ADMIN_STATUS_TRANSITIONS[support_request.status]:
            raise ValidationError({
                "status": (
                    f"Cannot change status from {support_request.status} "
                    f"to {new_status}."
                )
            })

        previous_status = support_request.status
        now = timezone.now()
        support_request.status = new_status
        update_fields = ["status", "updated_at"]
        if new_status == SupportRequest.Status.RESOLVED:
            support_request.resolved_at = now
            update_fields.append("resolved_at")
        elif new_status == SupportRequest.Status.CLOSED:
            support_request.closed_at = now
            update_fields.append("closed_at")
        support_request.save(update_fields=update_fields)
        audit_record(
            actor=actor,
            action="support.request.status_changed",
            target=support_request,
            details={
                "ticket_reference": support_request.ticket_reference,
                "previous_status": previous_status,
                "new_status": new_status,
            },
        )

    after_commit(lambda sr=support_request, ns=new_status: notify_status_change(sr, ns))
    return support_request


def add_support_message(*, request_id, sender, body):
    body = (body or "").strip()
    if not body:
        raise ValidationError({"body": "A message is required."})
    if len(body) > MAX_SUPPORT_MESSAGE_LENGTH:
        raise ValidationError({"body": "Message must be 2000 characters or fewer."})

    with transaction.atomic():
        support_request = _locked_request(request_id)
        is_requester = (
            sender.pk == support_request.requester_id
            and sender.is_active
            and sender.status == User.AccountStatus.ACTIVE
            and (
                (
                    support_request.requester_type
                    == SupportRequest.RequesterType.CUSTOMER
                    and sender.role == User.Role.CUSTOMER
                )
                or (
                    support_request.requester_type
                    == SupportRequest.RequesterType.VENDOR
                    and sender.role == User.Role.VENDOR
                )
            )
        )
        is_admin = _is_active_admin(sender)
        if not is_requester and not is_admin:
            raise PermissionDenied("You cannot reply to this support request.")
        if support_request.status == SupportRequest.Status.CLOSED:
            raise ValidationError({"status": "Closed requests cannot receive replies."})

        message = SupportMessage(
            support_request=support_request,
            sender=sender,
            body=body,
        )
        message.full_clean()
        message.save(force_insert=True)

        should_reopen = (
            support_request.status == SupportRequest.Status.RESOLVED
            or (is_admin and support_request.status == SupportRequest.Status.OPEN)
        )
        if should_reopen:
            support_request.status = SupportRequest.Status.IN_PROGRESS
            support_request.resolved_at = None
            support_request.save(
                update_fields=("status", "resolved_at", "updated_at")
            )

        audit_record(
            actor=sender,
            action="support.message.added",
            target=support_request,
            details={
                "ticket_reference": support_request.ticket_reference,
                "sender_role": sender.role,
                "message_id": str(message.message_id),
            },
        )

    if is_admin:
        after_commit(lambda sr=support_request: notify_admin_message(sr))
    else:
        after_commit(lambda sr=support_request: notify_requester_message(sr))

    return message
