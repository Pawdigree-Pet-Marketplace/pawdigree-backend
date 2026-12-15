from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.permissions import IsCustomer

from .bulk_serializers import (
    BulkBookingCreateSerializer,
    BulkBookingResultSerializer,
)
from .pet_serializers import pet_details
from .services import create_bookings_bulk


@extend_schema(
    tags=["bookings"],
    summary="Book several times of one service at once",
    description=(
        "Books 1 to 20 start times (on at most 7 different Kampala dates) "
        "of one service for the authenticated customer, all or nothing. "
        "A start time can be any whole minute (seconds must be 0) in the future "
        "where the whole session, start to start + service duration, fits inside "
        "one weekly opening window (Kampala time) and doesn't overlap a pending "
        "or accepted booking of the service or another time in the same request. "
        "Every booking starts as pending, shares one group_id and keeps the "
        "service price at booking time. If any time can't be booked, "
        "nothing is created and the 409 body lists each affected time with "
        "a reason: already_booked (overlaps a booking of the service), "
        "outside_availability, in_the_past, invalid_start_time (seconds not 0), "
        "overlaps_your_booking, overlaps_another_slot (two times in the request "
        "overlap) or service_unavailable."
    ),
    request=BulkBookingCreateSerializer,
    responses={
        201: BulkBookingResultSerializer,
        400: OpenApiResponse(description="The request is invalid."),
        401: OpenApiResponse(description="Authentication is required."),
        403: OpenApiResponse(description="Only customer accounts may use this endpoint."),
        409: OpenApiResponse(description="Some times can't be booked."),
    },
)
class BookingBulkCreateView(generics.GenericAPIView):
    """A customer books several free times of one service in one request."""

    serializer_class = BulkBookingCreateSerializer
    permission_classes = (IsAuthenticated, IsCustomer)

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        starts = [slot["start_at"] for slot in data["slots"]]

        group_id, bookings = create_bookings_bulk(
            request.user, data["service"], starts, data.get("notes", ""),
            pet=pet_details(data),
            payment_method=data["payment_method"],
        )

        payload = {
            "group_id": group_id,
            "service": bookings[0].service,
            "slot_count": len(bookings),
            "unit_price": bookings[0].price,
            "total_price": sum(booking.price for booking in bookings),
            "bookings": bookings,
        }
        return Response(
            BulkBookingResultSerializer(payload).data,
            status=status.HTTP_201_CREATED,
        )
