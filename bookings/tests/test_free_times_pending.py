from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from bookings.models import Booking
from bookings.tests.helpers import add_slot, at, future_date, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user
from services.models import Service


class FreeTimesPendingTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        vendor = make_user("pendtimes_vendor", User.Role.VENDOR)
        self.customer = make_user("pendtimes_customer", User.Role.CUSTOMER)
        business = make_business(vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])

        self.service = make_service(business, duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)
        self.url = reverse("booking-service-times", args=[self.service.pk])

    def book(self, hour, status_value):
        start = at(self.day, hour)
        return Booking.objects.create(
            customer=self.customer,
            service=self.service,
            start_at=start,
            end_at=start + timedelta(minutes=self.service.duration),
            status=status_value,
        )

    def get(self):
        response = self.client.get(self.url, {"date": self.day.isoformat()})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data

    def iso(self, *hours):
        return [at(self.day, hour).isoformat() for hour in hours]

    def test_no_bookings_means_no_pending_times(self):
        data = self.get()

        self.assertEqual(data["times"], self.iso(9, 10, 11))
        self.assertEqual(data["pending_times"], [])

    def test_pending_booking_moves_its_time_to_pending_times(self):
        self.book(10, Booking.Status.PENDING)

        data = self.get()

        self.assertEqual(data["times"], self.iso(9, 11))
        self.assertEqual(data["pending_times"], self.iso(10))

    def test_accepted_booking_is_in_neither_list(self):
        self.book(10, Booking.Status.ACCEPTED)

        data = self.get()

        self.assertEqual(data["times"], self.iso(9, 11))
        self.assertEqual(data["pending_times"], [])

    def test_cancelled_and_declined_bookings_free_their_times(self):
        self.book(9, Booking.Status.CANCELLED)
        self.book(10, Booking.Status.DECLINED)

        data = self.get()

        self.assertEqual(data["times"], self.iso(9, 10, 11))
        self.assertEqual(data["pending_times"], [])

    def test_pending_times_are_in_order(self):
        self.book(11, Booking.Status.PENDING)
        self.book(9, Booking.Status.PENDING)

        self.assertEqual(self.get()["pending_times"], self.iso(9, 11))

    def test_unavailable_service_has_no_times_or_pending_times(self):
        self.book(10, Booking.Status.PENDING)
        self.service.availability_status = Service.AvailabilityStatus.UNAVAILABLE
        self.service.save()

        data = self.get()

        self.assertEqual(data["times"], [])
        self.assertEqual(data["pending_times"], [])
