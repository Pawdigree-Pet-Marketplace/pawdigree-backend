from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from bookings.models import Booking
from bookings.pet_serializers import PET_FIELDS
from bookings.serializers import (
    AdminBookingSerializer,
    BookingSerializer,
    VendorBookingSerializer,
)
from bookings.tests.helpers import make_service
from cart.tests.helpers import make_business, make_user

PET = {
    "pet_type": "dog",
    "pet_name": "Max",
    "pet_breed": "Labrador",
    "pet_age_months": 24,
    "symptoms": "Limping on the left leg.",
}


class BookingPetDetailsReadTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = make_user("pet_read_admin", User.Role.ADMIN)
        self.vendor = make_user("pet_read_vendor", User.Role.VENDOR)
        self.customer = make_user("pet_read_customer", User.Role.CUSTOMER)
        self.business = make_business(self.vendor, name="Pet Read Business")
        self.service = make_service(self.business, name="Pet Read Service")

    def make_booking(self, **extra):
        start_at = timezone.now() + timedelta(days=5)
        return Booking.objects.create(
            customer=self.customer,
            service=self.service,
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            **extra,
        )

    def rows(self, url_name, user):
        self.client.force_authenticate(user=user)
        response = self.client.get(reverse(url_name))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        if url_name == "admin-booking-list":
            return response.data["results"]
        return response.data

    def assert_pet_values(self, row):
        for name, value in PET.items():
            with self.subTest(field=name):
                self.assertEqual(row[name], value)

    def assert_empty_pet_values(self, row):
        for name in ("pet_type", "pet_name", "pet_breed", "symptoms"):
            with self.subTest(field=name):
                self.assertEqual(row[name], "")
        self.assertIsNone(row["pet_age_months"])

    #pet details are shown

    def test_customer_list_shows_pet_details(self):
        self.make_booking(**PET)
        rows = self.rows("booking-customer-list", self.customer)
        self.assertEqual(len(rows), 1)
        self.assert_pet_values(rows[0])

    def test_vendor_list_shows_pet_details(self):
        self.make_booking(**PET)
        rows = self.rows("booking-vendor-list", self.vendor)
        self.assertEqual(len(rows), 1)
        self.assert_pet_values(rows[0])

    def test_admin_list_shows_pet_details(self):
        self.make_booking(**PET)
        rows = self.rows("admin-booking-list", self.admin)
        self.assertEqual(len(rows), 1)
        self.assert_pet_values(rows[0])

    #old bookings without pet details

    def test_old_booking_without_pet_details_on_all_lists(self):
        self.make_booking()
        cases = (
            ("booking-customer-list", self.customer),
            ("booking-vendor-list", self.vendor),
            ("admin-booking-list", self.admin),
        )
        for url_name, user in cases:
            with self.subTest(url=url_name):
                rows = self.rows(url_name, user)
                self.assertEqual(len(rows), 1)
                self.assert_empty_pet_values(rows[0])

    #read-only

    def test_pet_fields_are_read_only_on_all_serializers(self):
        for serializer_class in (
            BookingSerializer,
            VendorBookingSerializer,
            AdminBookingSerializer,
        ):
            serializer = serializer_class()
            for name in PET_FIELDS:
                with self.subTest(serializer=serializer_class.__name__, field=name):
                    self.assertIn(name, serializer.fields)
                    self.assertTrue(serializer.fields[name].read_only)

    def test_payment_and_acceptance_fields_are_read_only_on_all_serializers(self):
        for serializer_class in (
            BookingSerializer,
            VendorBookingSerializer,
            AdminBookingSerializer,
        ):
            serializer = serializer_class()
            for name in (
                "accepted_at",
                "payment_method",
                "payment_status",
                "payment_due_at",
                "can_pay",
            ):
                with self.subTest(serializer=serializer_class.__name__, field=name):
                    self.assertIn(name, serializer.fields)
                    self.assertTrue(serializer.fields[name].read_only)

    def test_can_pay_rule(self):
        now = timezone.now()
        booking = self.make_booking(
            status=Booking.Status.ACCEPTED,
            payment_method=Booking.PaymentMethod.ONLINE,
            payment_status=Booking.PaymentStatus.UNPAID,
            accepted_at=now - timedelta(minutes=5),
        )
        self.assertTrue(booking.can_pay)

        booking.status = Booking.Status.PENDING
        self.assertFalse(booking.can_pay)
        booking.status = Booking.Status.ACCEPTED
        booking.payment_status = Booking.PaymentStatus.PAID
        self.assertFalse(booking.can_pay)
        booking.payment_status = Booking.PaymentStatus.UNPAID
        booking.payment_method = Booking.PaymentMethod.AT_VISIT
        self.assertFalse(booking.can_pay)
        booking.payment_method = Booking.PaymentMethod.ONLINE
        booking.payment_due_at = now - timedelta(seconds=1)
        self.assertFalse(booking.can_pay)

    def test_pet_input_never_reaches_validated_data(self):
        for serializer_class in (
            BookingSerializer,
            VendorBookingSerializer,
            AdminBookingSerializer,
        ):
            with self.subTest(serializer=serializer_class.__name__):
                serializer = serializer_class(data=dict(PET))
                serializer.is_valid()
                for name in PET_FIELDS:
                    self.assertNotIn(name, serializer.validated_data)
