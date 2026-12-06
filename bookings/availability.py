from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

from services.models import Service

from .models import ACTIVE_STATUSES, Booking

MINUTE = timedelta(minutes=1)


def booking_tz():
    return ZoneInfo(settings.BOOKING_TIME_ZONE)


def weekly_windows(service, day, weekly_slots=None):
    """The service's opening windows on one date, as (start, end) aware datetimes."""
    tz = booking_tz()
    if weekly_slots is None:
        weekly_slots = service.availability_slots.filter(weekday=day.weekday())
    return sorted(
        (
            datetime.combine(day, slot.start_time, tzinfo=tz),
            datetime.combine(day, slot.end_time, tzinfo=tz),
        )
        for slot in weekly_slots
    )


def candidate_starts(service, day, weekly_slots=None):
    """The back-to-back starts the weekly slots allow on one date, past or taken.

    Each weekly slot is cut into starts the length of the service. This is
    the grid the booking page suggests; bulk booking also accepts other
    starts that fit (see slot_problems).
    """
    duration = timedelta(minutes=service.duration)

    candidates = []
    for start, window_end in weekly_windows(service, day, weekly_slots):
        while start + duration <= window_end:
            candidates.append(start)
            start += duration
    return candidates


def service_bookings(service, span_start, span_end, exclude_id=None):
    """(start_at, end_at, status) of the pending and accepted bookings that
    overlap the span, optionally leaving one booking out."""
    bookings = Booking.objects.filter(
        service=service,
        status__in=ACTIVE_STATUSES,
        start_at__lt=span_end,
        end_at__gt=span_start,
    )
    if exclude_id is not None:
        bookings = bookings.exclude(pk=exclude_id)
    return list(bookings.values_list("start_at", "end_at", "status"))


def _classify(start, end, bookings):
    """'free', 'pending' or 'taken' for start..end against active bookings.

    Any overlap with an accepted booking is 'taken'; overlapping only
    pending bookings is 'pending'.
    """
    state = "free"
    for b_start, b_end, status in bookings:
        if b_start < end and b_end > start:
            if status != Booking.Status.PENDING:
                return "taken"
            state = "pending"
    return state


def free_start_times(service, day, exclude_booking_id=None):
    """Bookable grid start times (aware datetimes) for one service on one date.

    Times in the past, and times that overlap a pending or accepted
    booking, are left out. A service marked unavailable has no free times.
    """
    if service.availability_status != Service.AvailabilityStatus.AVAILABLE:
        return []

    candidates = candidate_starts(service, day)
    if not candidates:
        return []

    duration = timedelta(minutes=service.duration)
    bookings = service_bookings(
        service,
        min(candidates),
        max(candidates) + duration,
        exclude_id=exclude_booking_id,
    )

    now = timezone.now()
    return [
        start
        for start in candidates
        if start > now and _classify(start, start + duration, bookings) == "free"
    ]


def slot_problems(service, customer, starts):
    """Why each requested start can't be booked, as {start: reason}.

    Any start is allowed if it is on a whole minute, in the future, and the
    whole session fits inside one weekly window without overlapping a
    pending or accepted booking. Starts that are fine are left out. The
    first reason that applies wins: service_unavailable, invalid_start_time,
    in_the_past, outside_availability, already_booked, overlaps_your_booking,
    overlaps_another_slot.
    """
    if service.availability_status != Service.AvailabilityStatus.AVAILABLE:
        return {start: "service_unavailable" for start in starts}

    tz = booking_tz()
    duration = timedelta(minutes=service.duration)
    now = timezone.now()

    windows = {
        day: weekly_windows(service, day)
        for day in {start.astimezone(tz).date() for start in starts}
    }
    span_start, span_end = min(starts), max(starts) + duration
    taken = service_bookings(service, span_start, span_end)
    mine = list(
        Booking.objects.filter(
            customer=customer,
            status__in=ACTIVE_STATUSES,
            start_at__lt=span_end,
            end_at__gt=span_start,
        ).values_list("start_at", "end_at")
    )

    problems = {}
    previous_end = None
    for start in sorted(starts):
        end = start + duration
        day_windows_ = windows[start.astimezone(tz).date()]
        if start.second or start.microsecond:
            problems[start] = "invalid_start_time"
        elif start <= now:
            problems[start] = "in_the_past"
        elif not any(w_start <= start and end <= w_end for w_start, w_end in day_windows_):
            problems[start] = "outside_availability"
        elif any(b_start < end and b_end > start for b_start, b_end, _ in taken):
            problems[start] = "already_booked"
        elif any(b_start < end and b_end > start for b_start, b_end in mine):
            problems[start] = "overlaps_your_booking"
        elif previous_end is not None and start < previous_end:
            problems[start] = "overlaps_another_slot"
        previous_end = end
    return problems


def _merge(intervals):
    """Sorted intervals with overlapping or touching ones joined."""
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _subtract(window, blockers):
    """The parts of one (start, end) window not covered by merged blockers."""
    start, end = window
    parts = []
    for b_start, b_end in blockers:
        if start >= end:
            break
        if b_end <= start or b_start >= end:
            continue
        if b_start > start:
            parts.append((start, b_start))
        start = max(start, b_end)
    if start < end:
        parts.append((start, end))
    return parts


def day_windows(windows, bookings, duration, now):
    """Free and pending windows for one date, as lists of (start, end).

    free: the opening windows minus every pending and accepted booking,
    starting no earlier than the next whole minute, merged, each at least
    `duration` long. Any start in a free window with the whole session
    inside it can be booked.
    pending: the time held by pending bookings inside the opening windows,
    merged (also from the next whole minute).
    """
    earliest = (now + MINUTE).replace(second=0, microsecond=0)
    blockers = _merge((start, end) for start, end, _ in bookings)
    pending = _merge(
        (start, end)
        for start, end, status in bookings
        if status == Booking.Status.PENDING
    )

    free, held = [], []
    for w_start, w_end in windows:
        for start, end in _subtract((max(w_start, earliest), w_end), blockers):
            if end - start >= duration:
                free.append((start, end))
        for start, end in pending:
            start, end = max(start, w_start, earliest), min(end, w_end)
            if start < end:
                held.append((start, end))
    return free, _merge(held)


def range_availability(service, first_day, last_day):
    """Availability for every date from first_day to last_day, inclusive.

    Uses the same rules as slot_problems. Loads the weekly slots and the
    active bookings once for the whole range.

    Returns one dict per date with:
    times: grid starts that can be booked now
    pending_times: grid starts held only by pending bookings
    free_windows: [(start, end)] open time nobody holds, each at least the
        service duration; any start inside with the session fitting is bookable
    pending_windows: [(start, end)] time held by pending bookings
    Accepted bookings are in none of them.
    """
    available = service.availability_status == Service.AvailabilityStatus.AVAILABLE
    tz = booking_tz()
    duration = timedelta(minutes=service.duration)

    weekly = {}
    bookings = []
    if available:
        for slot in service.availability_slots.all():
            weekly.setdefault(slot.weekday, []).append(slot)
        range_start = datetime.combine(first_day, time.min, tzinfo=tz)
        range_end = datetime.combine(last_day + timedelta(days=1), time.min, tzinfo=tz)
        bookings = service_bookings(service, range_start, range_end)

    now = timezone.now()
    days = []
    day = first_day
    while day <= last_day:
        entry = {
            "date": day,
            "times": [],
            "pending_times": [],
            "free_windows": [],
            "pending_windows": [],
        }
        if available:
            slots = weekly.get(day.weekday(), [])
            day_start = datetime.combine(day, time.min, tzinfo=tz)
            day_end = day_start + timedelta(days=1)
            day_bookings = [
                booking for booking in bookings
                if booking[0] < day_end and booking[1] > day_start
            ]
            for start in candidate_starts(service, day, slots):
                if start <= now:
                    continue
                state = _classify(start, start + duration, day_bookings)
                if state == "free":
                    entry["times"].append(start)
                elif state == "pending":
                    entry["pending_times"].append(start)
            entry["free_windows"], entry["pending_windows"] = day_windows(
                weekly_windows(service, day, slots), day_bookings, duration, now
            )
        days.append(entry)
        day += timedelta(days=1)
    return days
