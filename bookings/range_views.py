from datetime import datetime

from django.conf import settings
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from services.views import public_services

from .availability import booking_tz, range_availability

MAX_RANGE_DAYS = 62


class WindowSerializer(serializers.Serializer):
    start_at = serializers.CharField()
    end_at = serializers.CharField()


def iso_windows(windows, tz):
    return [
        {
            "start_at": start.astimezone(tz).isoformat(),
            "end_at": end.astimezone(tz).isoformat(),
        }
        for start, end in windows
    ]


class RangeDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    times = serializers.ListField(child=serializers.CharField())
    pending_times = serializers.ListField(child=serializers.CharField())
    free_windows = WindowSerializer(many=True)
    pending_windows = WindowSerializer(many=True)


class RangeAvailabilitySerializer(serializers.Serializer):
    service_id = serializers.IntegerField()
    timezone = serializers.CharField()
    duration = serializers.IntegerField()
    days = RangeDaySerializer(many=True)


def parse_range(params):
    """Read ?from= and ?to= as dates; 400 with field-level errors if invalid."""
    values, errors = {}, {}
    for key in ("from", "to"):
        raw = params.get(key)
        if not raw:
            errors[key] = ["This query parameter is required."]
            continue
        try:
            values[key] = serializers.DateField().to_internal_value(raw)
        except serializers.ValidationError as exc:
            errors[key] = exc.detail
    if errors:
        raise serializers.ValidationError(errors)

    first, last = values["from"], values["to"]
    if last < first:
        raise serializers.ValidationError({"to": ["'to' can't be before 'from'."]})
    if (last - first).days + 1 > MAX_RANGE_DAYS:
        raise serializers.ValidationError(
            {"to": [f"The range can't be longer than {MAX_RANGE_DAYS} days."]}
        )
    return first, last


@extend_schema(
    tags=["bookings"],
    summary="Availability for a service over a date range",
    description=(
        "Public. Returns every date from 'from' to 'to' (inclusive, Africa/Kampala "
        "dates, at most 62 days), including dates with no free times. 'times' can be "
        "booked now; 'pending_times' are held by a pending booking. Accepted bookings "
        "appear in neither list. A 'from' in the past starts from today. A service "
        "marked unavailable has empty lists for every date. 'free_windows' are the open "
        "hours minus pending and accepted bookings, each at least the service duration "
        "long; any start on a whole minute inside one with the session fitting can be "
        "booked. 'pending_windows' are the time held by pending bookings."
    ),
    parameters=[
        OpenApiParameter("from", str, required=True, description="First date, YYYY-MM-DD."),
        OpenApiParameter("to", str, required=True, description="Last date, YYYY-MM-DD."),
    ],
    responses={
        200: RangeAvailabilitySerializer,
        400: OpenApiResponse(description="Missing or invalid dates, or a range over 62 days."),
        404: OpenApiResponse(description="The service doesn't exist or isn't public."),
    },
)
class ServiceRangeAvailabilityView(generics.GenericAPIView):
    """Bookable and pending start times for one service over a date range."""

    serializer_class = RangeAvailabilitySerializer
    permission_classes = (AllowAny,)

    def get(self, request, service_id):
        service = get_object_or_404(public_services(), pk=service_id)
        first, last = parse_range(request.query_params)

        tz = booking_tz()
        first = max(first, datetime.now(tz).date())
        days = range_availability(service, first, last) if first <= last else []

        payload = {
            "service_id": service.pk,
            "timezone": settings.BOOKING_TIME_ZONE,
            "duration": service.duration,
            "days": [
                {
                    "date": day["date"],
                    "times": [t.astimezone(tz).isoformat() for t in day["times"]],
                    "pending_times": [
                        t.astimezone(tz).isoformat() for t in day["pending_times"]
                    ],
                    "free_windows": iso_windows(day["free_windows"], tz),
                    "pending_windows": iso_windows(day["pending_windows"], tz),
                }
                for day in days
            ],
        }
        return Response(RangeAvailabilitySerializer(payload).data)
