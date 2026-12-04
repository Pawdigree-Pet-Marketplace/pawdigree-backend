from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

from services.models import Service

from .models import ACTIVE_STATUSES, Booking


def booking_tz():
    return ZoneInfo(settings.BOOKING_TIME_ZONE)


def candidate_starts(service, day):
    """Every start the weekly slots allow on one date, past or taken.

    Each weekly slot is cut into back-to-back starts the length of the
    service.
    """
    tz = booking_tz()
    duration = timedelta(minutes=service.duration)

    candidates = []
    for slot in service.availability_slots.filter(weekday=day.weekday()):
        start = datetime.combine(day, slot.start_time, tzinfo=tz)
        window_end = datetime.combine(day, slot.end_time, tzinfo=tz)
        while start + duration <= window_end:
            candidates.append(start)
            start += duration
    return candidates


def free_start_times(service, day):
    """Bookable start times (aware datetimes) for one service on one date.

    Times in the past, and times held by a pending or accepted booking,
    are left out. A service marked unavailable has no free times.
    """
    if service.availability_status != Service.AvailabilityStatus.AVAILABLE:
        return []

    candidates = candidate_starts(service, day)

    day_start = datetime.combine(day, time.min, tzinfo=booking_tz())
    taken = set(
        Booking.objects.filter(
            service=service,
            status__in=ACTIVE_STATUSES,
            start_at__gte=day_start,
            start_at__lt=day_start + timedelta(days=1),
        ).values_list("start_at", flat=True)
    )

    now = timezone.now()
    return [start for start in candidates if start > now and start not in taken]


def slot_problems(service, customer, starts):
    """Why each requested start can't be booked, as {start: reason}.

    Starts that are fine are left out. The first reason that applies wins:
    service_unavailable, in_the_past, outside_availability, already_booked,
    overlaps_your_booking.
    """
    if service.availability_status != Service.AvailabilityStatus.AVAILABLE:
        return {start: "service_unavailable" for start in starts}

    duration = timedelta(minutes=service.duration)
    now = timezone.now()

    allowed = set()
    for day in {start.astimezone(booking_tz()).date() for start in starts}:
        allowed.update(candidate_starts(service, day))

    active = Booking.objects.filter(
        status__in=ACTIVE_STATUSES,
        start_at__lt=max(starts) + duration,
        end_at__gt=min(starts),
    )
    taken = set(active.filter(service=service).values_list("start_at", flat=True))
    mine = list(active.filter(customer=customer).values_list("start_at", "end_at"))

    problems = {}
    for start in starts:
        end = start + duration
        if start <= now:
            problems[start] = "in_the_past"
        elif start not in allowed:
            problems[start] = "outside_availability"
        elif start in taken:
            problems[start] = "already_booked"
        elif any(s < end and e > start for s, e in mine):
            problems[start] = "overlaps_your_booking"
    return problems
