from django.conf import settings
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import AvailabilitySlot
from .views import public_services


class WeeklyWindowSerializer(serializers.Serializer):
    start_time = serializers.CharField()
    end_time = serializers.CharField()


class WeeklyDaySerializer(serializers.Serializer):
    weekday = serializers.IntegerField()
    windows = WeeklyWindowSerializer(many=True)


class WeeklyHoursSerializer(serializers.Serializer):
    service_id = serializers.IntegerField()
    timezone = serializers.CharField()
    duration = serializers.IntegerField()
    weekly_hours = WeeklyDaySerializer(many=True)


@extend_schema(
    tags=["services"],
    summary="Weekly opening hours of a service",
    description=(
        "Public. Returns the weekly hours the vendor configured, not what is "
        "still free. Always seven entries, weekday 0 (Monday) to 6 (Sunday), "
        "each with its windows as 24-hour HH:MM start_time and end_time in "
        "Africa/Kampala time. A closed day has an empty windows list."
    ),
    responses={
        200: WeeklyHoursSerializer,
        404: OpenApiResponse(description="The service doesn't exist or isn't public."),
    },
)
class ServiceWeeklyHoursView(generics.GenericAPIView):
    """The configured weekly opening hours of one public service."""

    serializer_class = WeeklyHoursSerializer
    permission_classes = (AllowAny,)

    def get(self, request, service_id):
        service = get_object_or_404(public_services(), pk=service_id)

        windows = {day.value: [] for day in AvailabilitySlot.Weekday}
        for slot in service.availability_slots.all():
            windows[slot.weekday].append(
                {
                    "start_time": slot.start_time.strftime("%H:%M"),
                    "end_time": slot.end_time.strftime("%H:%M"),
                }
            )

        payload = {
            "service_id": service.pk,
            "timezone": settings.BOOKING_TIME_ZONE,
            "duration": service.duration,
            "weekly_hours": [
                {"weekday": weekday, "windows": windows[weekday]}
                for weekday in sorted(windows)
            ],
        }
        return Response(WeeklyHoursSerializer(payload).data)
