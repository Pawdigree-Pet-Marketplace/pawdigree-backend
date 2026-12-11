from notification.models import Notification
from notification.services import create_notification

from .availability import booking_tz
from .models import Booking

T = Notification.Type


def _load(booking_id):
    return Booking.objects.select_related(
        "service__business__vendor", "customer"
    ).get(pk=booking_id)


def _when(booking):
    return booking.start_at.astimezone(booking_tz()).strftime("%a %d %b, %H:%M")


def _customer_name(booking):
    full_name = booking.customer.get_full_name().strip()
    return full_name or booking.customer.username


def _pet_summary(booking):
    """"Max (Dog, 2 years)" from the pet fields; empty when none were given."""
    if not booking.pet_type:
        return ""
    details = [booking.get_pet_type_display()]
    months = booking.pet_age_months
    if months is not None:
        if months < 24:
            details.append(f"{months} month{'s' if months != 1 else ''}")
        else:
            details.append(f"{months // 12} years")
    label = ", ".join(details)
    return f"{booking.pet_name} ({label})" if booking.pet_name else label


def _pet_note(booking):
    summary = _pet_summary(booking)
    return f" Pet: {summary}." if summary else ""


def _group_context(booking):
    """" (1 of 3 in your request)" for a booking made together with others."""
    if not booking.group_id:
        return ""
    ids = list(
        Booking.objects.filter(group_id=booking.group_id)
        .order_by("start_at", "pk")
        .values_list("pk", flat=True)
    )
    if len(ids) < 2:
        return ""
    return f" ({ids.index(booking.pk) + 1} of {len(ids)} in your request)"


def _vendor_notice(booking, ntype, message, key):
    business = booking.service.business
    create_notification(
        business.vendor, ntype, message,
        reference_id=booking.pk, reference_type="booking",
        business=business, event_key=key,
    )


def notify_booking_created(booking_id):
    booking = _load(booking_id)
    _vendor_notice(
        booking, T.BOOKING_NEW,
        f"New booking request from {_customer_name(booking)} for "
        f"{booking.service.name} on {_when(booking)}.{_pet_note(booking)}",
        f"booking-new:{booking.pk}",
    )


def notify_booking_status_changed(booking_id, new_status):
    """Vendor accepted, declined or completed: tell the customer."""
    booking = _load(booking_id)
    name, when = booking.service.name, _when(booking)
    at = f"{name} at {booking.service.business.name}"
    group = _group_context(booking)
    if new_status == Booking.Status.ACCEPTED:
        message = f"Your booking for {at} on {when}{group} was confirmed."
    elif new_status == Booking.Status.DECLINED:
        reason = f" Reason: {booking.decision_reason}" if booking.decision_reason else ""
        message = f"Your booking for {at} on {when}{group} was declined.{reason}"
    elif new_status == Booking.Status.COMPLETED:
        message = f"Your booking for {at} is complete. You can now leave a review."
    else:
        return
    create_notification(
        booking.customer, T.BOOKING_UPDATED, message,
        reference_id=booking.pk, reference_type="booking",
        event_key=f"booking-status:{booking.pk}:{new_status}",
    )


def notify_booking_cancelled(booking_id):
    booking = _load(booking_id)
    _vendor_notice(
        booking, T.BOOKING_CANCELLED,
        f"{_customer_name(booking)} cancelled the booking for "
        f"{booking.service.name} on {_when(booking)}.{_pet_note(booking)}",
        f"booking-cancelled:{booking.pk}",
    )


def notify_booking_admin_cancelled(booking_id):
    """Notify the customer and vendor about an administrator cancellation."""
    booking = _load(booking_id)
    name, when = booking.service.name, _when(booking)

    create_notification(
        booking.customer,
        T.BOOKING_CANCELLED,
        f"An administrator cancelled your booking for {name} "
        f"at {booking.service.business.name} on {when}.",
        reference_id=booking.pk,
        reference_type="booking",
        event_key=f"booking-admin-cancelled:{booking.pk}:customer",
    )
    _vendor_notice(
        booking,
        T.BOOKING_CANCELLED,
        f"An administrator cancelled {_customer_name(booking)}'s booking for "
        f"{name} on {when}.{_pet_note(booking)}",
        f"booking-admin-cancelled:{booking.pk}:vendor",
    )


def notify_booking_rescheduled(booking_id):
    booking = _load(booking_id)
    _vendor_notice(
        booking, T.BOOKING_RESCHEDULED,
        f"{_customer_name(booking)} moved their booking for {booking.service.name} to "
        f"{_when(booking)}.{_pet_note(booking)} It needs your approval again.",
        f"booking-rescheduled:{booking.pk}:{int(booking.start_at.timestamp())}",
    )


def notify_booking_reminder(booking_id):
    """Idempotent: running the job twice sends one reminder per start time."""
    booking = _load(booking_id)
    if booking.status != Booking.Status.ACCEPTED:
        return
    create_notification(
        booking.customer, T.BOOKING_REMINDER,
        f"Reminder: your booking for {booking.service.name} "
        f"at {booking.service.business.name} is on {_when(booking)}.",
        reference_id=booking.pk, reference_type="booking",
        event_key=f"booking-reminder:{booking.pk}:{int(booking.start_at.timestamp())}",
    )


def notify_booking_group_created(group_id):
    """One notification each for the vendor and the customer per booking group."""
    bookings = list(
        Booking.objects.select_related("service__business__vendor", "customer")
        .filter(group_id=group_id)
        .order_by("start_at")
    )
    if not bookings:
        return

    first, last = bookings[0], bookings[-1]
    name, count = first.service.name, len(bookings)
    business = first.service.business.name
    customer = _customer_name(first)
    pet = _pet_note(first)

    if count == 1:
        vendor_message = (
            f"New booking request from {customer} for {name} on {_when(first)}.{pet}"
        )
        customer_message = (
            f"Your booking request for {name} at {business} on {_when(first)} "
            "was sent to the vendor."
        )
    else:
        span = f"{count} times, from {_when(first)} to {_when(last)}"
        vendor_message = f"New booking request from {customer} for {name}: {span}.{pet}"
        customer_message = (
            f"Your booking request for {name} at {business} ({span}) was sent to the vendor. "
            "The vendor will answer each time separately."
        )

    _vendor_notice(
        first, T.BOOKING_NEW, vendor_message, f"booking-group-new:{group_id}:vendor"
    )
    create_notification(
        first.customer, T.BOOKING_UPDATED, customer_message,
        reference_id=first.pk, reference_type="booking",
        event_key=f"booking-group-new:{group_id}:customer",
    )
