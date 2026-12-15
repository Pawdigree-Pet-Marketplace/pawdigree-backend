from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from bookings.models import Booking
from bookings.tests.helpers import make_service
from cart.tests.helpers import make_business, make_user


class BookingPaymentDeadlineTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.vendor = make_user("deadline_vendor", User.Role.VENDOR)
        self.customer = make_user("deadline_customer", User.Role.CUSTOMER)
        self.business = make_business(self.vendor)
        self.service = make_service(self.business)

    def make_booking(self, payment_method):
        end_at = timezone.now() + timedelta(days=3)
        return Booking.objects.create(
            customer=self.customer,
            service=self.service,
            start_at=end_at - timedelta(hours=1),
            end_at=end_at,
            payment_method=payment_method,
        )

    def accept(self, booking):
        self.client.force_authenticate(user=self.vendor)
        return self.client.patch(
            reverse("booking-vendor-status", args=[booking.booking_id]),
            {"status": Booking.Status.ACCEPTED},
            format="json",
        )

    def test_accepting_an_online_booking_sets_a_24_hour_deadline(self):
        booking = self.make_booking(Booking.PaymentMethod.ONLINE)
        response = self.accept(booking)
        self.assertEqual(response.status_code, 200)
        booking.refresh_from_db()
        self.assertIsNotNone(booking.accepted_at)
        self.assertEqual(
            booking.payment_due_at - booking.accepted_at, timedelta(hours=24)
        )
        self.assertTrue(booking.can_pay)

    def test_accepting_an_at_visit_booking_sets_no_deadline(self):
        booking = self.make_booking(Booking.PaymentMethod.AT_VISIT)
        self.assertEqual(self.accept(booking).status_code, 200)
        booking.refresh_from_db()
        self.assertIsNone(booking.payment_due_at)
        self.assertFalse(booking.can_pay)
