from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from common.permissions import IsCustomer
from payments.models import BookingPayment
from payments.serializers import (
    BookingPaymentSerializer,
    StartBookingPaymentSerializer,
)
from payments.services import start_booking_payment


@extend_schema(
    tags=["bookings"],
    summary="Start paying for an accepted online booking",
    request=StartBookingPaymentSerializer,
    responses={201: BookingPaymentSerializer},
)
class BookingPayView(APIView):
    """Start paying for a booking. Returns the link to send the customer to."""

    permission_classes = (IsAuthenticated, IsCustomer)

    def post(self, request, booking_id):
        serializer = StartBookingPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payment = start_booking_payment(
            request.user,
            booking_id,
            serializer.validated_data["method"],
        )
        return Response(
            BookingPaymentSerializer(payment).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema(
    tags=["bookings"],
    summary="The latest payment for one of my bookings",
    responses={200: BookingPaymentSerializer},
)
class BookingPaymentStatusView(APIView):
    """The latest payment for one of the customer's bookings. The frontend polls this."""

    permission_classes = (IsAuthenticated, IsCustomer)

    def get(self, request, booking_id):
        payment = (
            BookingPayment.objects.select_related("booking")
            .filter(booking_id=booking_id, booking__customer=request.user)
            .order_by("-id")
            .first()
        )
        if payment is None:
            raise NotFound("No payment found for this booking.")
        return Response(BookingPaymentSerializer(payment).data)
