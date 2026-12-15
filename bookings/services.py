import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError

from audit.services import record as record_audit
from notification.services import after_commit
from services.models import Service

from .availability import booking_tz, free_start_times, slot_problems
from .models import ACTIVE_STATUSES, Booking
from .notifications import (
    notify_booking_admin_cancelled,
    notify_booking_cancelled,
    notify_booking_created,
    notify_booking_group_created,
    notify_booking_rescheduled,
    notify_booking_status_changed,
)

# How long a customer has to pay an accepted online booking.
BOOKING_PAYMENT_WINDOW = timedelta(hours=24)


def create_booking(
    customer,
    service,
    start_at,
    notes="",
    pet=None,
    payment_method=Booking.PaymentMethod.AT_VISIT,
):
    """Book one free start time of a service for a customer."""
    day = start_at.astimezone(booking_tz()).date()

    try:
        with transaction.atomic():
            # The same service lock as bulk booking, so a single booking and
            # a bulk booking can't take overlapping times together.
            Service.objects.select_for_update().get(pk=service.pk)

            # The same list the booking form shows, so the two can't disagree.
            if start_at not in free_start_times(service, day):
                raise ValidationError(
                    {"start_at": "This time is not available for this service."}
                )

            booking = Booking.objects.create(
                customer=customer, service=service, start_at=start_at,
                end_at=start_at + timedelta(minutes=service.duration), notes=notes,
                price=service.price, payment_method=payment_method,
                **(pet or {}),
            )
            after_commit(lambda: notify_booking_created(booking.pk))
            return booking
    except IntegrityError:
        # Someone booked the same time between the check and the save.
        raise ValidationError(
            {"start_at": "This time was just booked by someone else."}
        )


def _own_booking(customer, booking_id):
    """Lock and return the customer's own booking; anyone else's is a 404."""
    try:
        return (
            Booking.objects.select_for_update()
            .select_related("service")
            .get(pk=booking_id, customer=customer)
        )
    except Booking.DoesNotExist:
        raise NotFound("Booking not found.")


def _apply_booking_status_transition(
    booking,
    new_status,
    reason="",
    *,
    allow_administrative_cancellation=False,
):
    """Validate and persist a transition on an already-locked booking.

    Actor ownership and lookup scopes belong to the public service functions;
    this helper only applies the shared lifecycle rules and the explicitly
    enabled administrator cancellation transitions.
    """
    reason = (reason or "").strip()
    current_status = booking.status

    if current_status == Booking.Status.PENDING:
        allowed_statuses = [Booking.Status.ACCEPTED, Booking.Status.DECLINED]
        if allow_administrative_cancellation:
            allowed_statuses.append(Booking.Status.CANCELLED)
        if new_status not in allowed_statuses:
            allowed = "accepted or declined"
            if allow_administrative_cancellation:
                allowed += " or cancelled"
            raise ValidationError(
                {"status": f"A pending booking can only be {allowed}."}
            )
    elif current_status == Booking.Status.ACCEPTED:
        allowed_statuses = [Booking.Status.COMPLETED]
        if allow_administrative_cancellation:
            allowed_statuses.append(Booking.Status.CANCELLED)
        if new_status not in allowed_statuses:
            allowed = "completed"
            if allow_administrative_cancellation:
                allowed += " or cancelled"
            raise ValidationError(
                {"status": f"An accepted booking can only be {allowed}."}
            )
    else:
        raise ValidationError(
            {
                "status": (
                    f"A {booking.get_status_display().lower()} booking "
                    "can't be changed."
                )
            }
        )

    if new_status == Booking.Status.DECLINED and not reason:
        raise ValidationError(
            {"decision_reason": "A reason is required when declining a booking."}
        )
    if (
        allow_administrative_cancellation
        and new_status == Booking.Status.CANCELLED
        and not reason
    ):
        raise ValidationError(
            {"reason": "A reason is required when an administrator cancels a booking."}
        )
    if (
        new_status == Booking.Status.COMPLETED
        and timezone.now() < booking.end_at
    ):
        raise ValidationError(
            {"status": "A booking can only be completed after it has ended."}
        )

    booking.status = new_status
    update_fields = ["status", "updated_at"]
    if new_status == Booking.Status.ACCEPTED:
        now = timezone.now()
        if booking.accepted_at is None:
            booking.accepted_at = now
            update_fields.append("accepted_at")
        if (
            booking.payment_method == Booking.PaymentMethod.ONLINE
            and booking.payment_status == Booking.PaymentStatus.UNPAID
        ):
            booking.payment_due_at = now + BOOKING_PAYMENT_WINDOW
            update_fields.append("payment_due_at")
    if new_status == Booking.Status.DECLINED:
        booking.decision_reason = reason
        update_fields.append("decision_reason")
    booking.save(update_fields=update_fields)
    return booking


def change_booking_status(vendor, booking_id, new_status, decision_reason=""):
    """Apply an allowed vendor transition to one of their bookings."""
    with transaction.atomic():
        try:
            booking = (
                Booking.objects.select_for_update(of=("self",))
                .select_related("service__business")
                .get(
                    pk=booking_id,
                    service__business__vendor=vendor,
                )
            )
        except Booking.DoesNotExist:
            raise NotFound("Booking not found.")

        booking = _apply_booking_status_transition(
            booking,
            new_status,
            decision_reason,
        )
        after_commit(lambda: notify_booking_status_changed(booking.pk, new_status))
        return booking


def admin_change_booking_status(
    *, administrator, booking_id, new_status, reason=""
):
    """Apply an approved administrative transition to any platform booking."""
    reason = (reason or "").strip()
    with transaction.atomic():
        try:
            booking = (
                Booking.objects.select_for_update(of=("self",))
                .select_related("service__business")
                .get(pk=booking_id)
            )
        except Booking.DoesNotExist:
            raise NotFound("Booking not found.")

        previous_status = booking.status
        booking = _apply_booking_status_transition(
            booking,
            new_status,
            reason,
            allow_administrative_cancellation=True,
        )
        record_audit(
            actor=administrator,
            action="booking.status_changed",
            target=booking,
            details={
                "previous_status": previous_status,
                "new_status": new_status,
                "reason": reason,
            },
        )

        if new_status == Booking.Status.CANCELLED:
            after_commit(
                lambda: notify_booking_admin_cancelled(booking.pk)
            )
        else:
            after_commit(
                lambda: notify_booking_status_changed(booking.pk, new_status)
            )
        return booking


def _require_changeable(booking, action):
    """Only pending or accepted bookings that haven't started can change."""
    if booking.status not in ACTIVE_STATUSES:
        raise ValidationError(
            {
                "status": (
                    f"A {booking.get_status_display().lower()} booking "
                    f"can't be {action}."
                )
            }
        )
    if booking.start_at <= timezone.now():
        raise ValidationError(
            {"start_at": f"A booking that has already started can't be {action}."}
        )


def cancel_booking(customer, booking_id):
    """Cancel the customer's own booking, which frees its time."""
    with transaction.atomic():
        booking = _own_booking(customer, booking_id)
        _require_changeable(booking, "cancelled")
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=["status", "updated_at"])
        after_commit(lambda: notify_booking_cancelled(booking.pk))
    return booking


def reschedule_booking(customer, booking_id, new_start_at):
    """Move the customer's own booking to another free time."""
    with transaction.atomic():
        booking = _own_booking(customer, booking_id)
        _require_changeable(booking, "rescheduled")

        if new_start_at == booking.start_at:
            raise ValidationError({"start_at": "Choose a different time."})

        Service.objects.select_for_update().get(pk=booking.service_id)

        day = new_start_at.astimezone(booking_tz()).date()
        if new_start_at not in free_start_times(
            booking.service, day, exclude_booking_id=booking.pk
        ):
            raise ValidationError(
                {"start_at": "This time is not available for this service."}
            )

        booking.start_at = new_start_at
        booking.end_at = new_start_at + timedelta(minutes=booking.service.duration)
        # The vendor has to approve the new time again. To keep the
        # current status instead, delete this line.
        booking.status = Booking.Status.PENDING

        try:
            with transaction.atomic():
                booking.save(update_fields=["start_at", "end_at", "status", "updated_at"])
        except IntegrityError:
            raise ValidationError(
                {"start_at": "This time was just booked by someone else."}
            )
        
        after_commit(lambda: notify_booking_rescheduled(booking.pk))
    return booking


class SlotConflict(APIException):
    """409: some requested times can't be booked, with the reason for each."""

    status_code = 409
    default_detail = "Some of these times can't be booked."
    default_code = "slot_conflict"

    def __init__(self, problems):
        slots = [
            {"start_at": start.astimezone(booking_tz()).isoformat(), "reason": reason}
            for start, reason in sorted(problems.items())
        ]
        super().__init__({"detail": self.default_detail, "slots": slots})


def create_bookings_bulk(
    customer,
    service,
    starts,
    notes="",
    pet=None,
    payment_method=Booking.PaymentMethod.AT_VISIT,
):
    """Book several free start times of one service, all or nothing.

    Every booking shares a new group_id and keeps the service's current
    price. If any time can't be booked, nothing is created and SlotConflict
    says why for each one.
    """
    if not starts:
        raise ValidationError({"slots": "Choose at least one time."})
    if len(set(starts)) != len(starts):
        raise ValidationError({"slots": "The same time was sent twice."})

    with transaction.atomic():
        # Lock the customer, then the service, so requests for the same
        # customer or the same service are checked one after the other.
        get_user_model().objects.select_for_update().get(pk=customer.pk)
        service = Service.objects.select_for_update().get(pk=service.pk)

        problems = slot_problems(service, customer, starts)
        if problems:
            raise SlotConflict(problems)

        group_id = uuid.uuid4()
        duration = timedelta(minutes=service.duration)
        bookings = [
            Booking(
                customer=customer, service=service, start_at=start,
                end_at=start + duration, notes=notes,
                group_id=group_id, price=service.price,
                payment_method=payment_method,
                **(pet or {}),
            )
            for start in sorted(starts)
        ]
        try:
            with transaction.atomic():
                bookings = Booking.objects.bulk_create(bookings)
        except IntegrityError:
            # A single booking slipped in between the check and the save.
            raise SlotConflict(
                slot_problems(service, customer, starts)
                or {start: "already_booked" for start in starts}
            )
        after_commit(lambda: notify_booking_group_created(group_id))
        return group_id, bookings
