from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from bookings.models import Booking
from bookings.tests.helpers import make_service
from cart.tests.helpers import make_business, make_user


class VendorBookingListTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.vendor = make_user("booking_vendor", User.Role.VENDOR)
        self.other_vendor = make_user("other_booking_vendor", User.Role.VENDOR)
        self.customer = make_user("booking_customer", User.Role.CUSTOMER)
        self.customer.first_name = "Jamie"
        self.customer.last_name = "Customer"
        self.customer.phone = "+256700123456"
        self.customer.save()
        self.business = make_business(self.vendor, name="Vendor One")
        self.other_business = make_business(self.other_vendor, name="Vendor Two")
        self.service = make_service(self.business, name="Dog Grooming")
        self.other_service = make_service(
            self.other_business, name="Cat Sitting"
        )
        self.url = reverse("booking-vendor-list")

    def make_booking(
        self, service=None, customer=None, status_value=Booking.Status.PENDING
    ):
        start_at = timezone.now() + timedelta(days=5)
        return Booking.objects.create(
            customer=customer or self.customer,
            service=service or self.service,
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            status=status_value,
            notes="Please call when you arrive.",
            decision_reason="Confirmed by vendor.",
        )

    def test_vendor_sees_their_own_bookings(self):
        statuses = [status_value for status_value, _ in Booking.Status.choices]
        for status_value in statuses:
            self.make_booking(status_value=status_value)
        self.client.force_authenticate(user=self.vendor)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 5)
        self.assertEqual({row["status"] for row in response.data}, set(statuses))

    def test_vendor_does_not_see_another_vendors_bookings(self):
        self.make_booking(service=self.other_service)
        self.client.force_authenticate(user=self.vendor)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    def test_customer_cannot_access_vendor_bookings(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_user_cannot_access_vendor_bookings(self):
        response = self.client.get(self.url)

        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_response_contains_vendor_facing_booking_fields(self):
        booking = self.make_booking()
        self.client.force_authenticate(user=self.vendor)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        row = response.data[0]
        self.assertEqual(
            set(row),
            {
                "booking_id",
                "group_id",
                "customer_id",
                "customer_name",
                "service_id",
                "service_name",
                "business_id",
                "business_name",
                "start_at",
                "end_at",
                "status",
                "accepted_at",
                "price",
                "payment_method",
                "payment_status",
                "payment_due_at",
                "can_pay",
                "notes",
                "pet_type",
                "pet_name",
                "pet_breed",
                "pet_age_months",
                "symptoms",
                "decision_reason",
                "created_at",
            },
        )
        self.assertEqual(row["booking_id"], booking.booking_id)
        self.assertIsNone(row["group_id"])
        self.assertEqual(row["customer_id"], self.customer.pk)
        self.assertEqual(row["customer_name"], "Jamie Customer")
        self.assertEqual(row["service_name"], "Dog Grooming")
        self.assertEqual(row["notes"], "Please call when you arrive.")
        self.assertEqual(row["decision_reason"], "Confirmed by vendor.")
        self.assertNotIn("email", row)
        self.assertNotIn("phone", row)

    def test_response_includes_the_service_id(self):
        booking = self.make_booking()
        self.client.force_authenticate(user=self.vendor)

        response = self.client.get(self.url)

        self.assertEqual(response.data[0]["service_id"], booking.service_id)
        self.assertEqual(response.data[0]["service_id"], self.service.pk)

    def test_bookings_are_newest_first_and_id_descending_for_equal_timestamps(self):
        older = self.make_booking()
        newer_first = self.make_booking()
        newer_second = self.make_booking()
        now = timezone.now()
        Booking.objects.filter(pk=older.pk).update(created_at=now - timedelta(days=1))
        Booking.objects.filter(pk__in=(newer_first.pk, newer_second.pk)).update(
            created_at=now
        )
        self.client.force_authenticate(user=self.vendor)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [row["booking_id"] for row in response.data],
            [newer_second.booking_id, newer_first.booking_id, older.booking_id],
        )


class VendorBookingFilterTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.vendor = make_user("filter_vendor", User.Role.VENDOR)
        self.other_vendor = make_user("filter_other_vendor", User.Role.VENDOR)
        self.customer = make_user("filter_customer", User.Role.CUSTOMER)

        self.grooming = make_business(self.vendor, name="Grooming Co")
        self.walks = make_business(self.vendor, name="Walks Co")
        self.foreign = make_business(self.other_vendor, name="Foreign Co")
        self.grooming_service = make_service(self.grooming, name="Grooming")
        self.walk_service = make_service(self.walks, name="Walks")
        self.foreign_service = make_service(self.foreign, name="Foreign")

        self.grooming_pending = self.make_booking(self.grooming_service, "pending")
        self.grooming_done = self.make_booking(self.grooming_service, "completed")
        self.walk_pending = self.make_booking(self.walk_service, "pending")
        self.foreign_pending = self.make_booking(self.foreign_service, "pending")

        self.url = reverse("booking-vendor-list")
        self.client.force_authenticate(self.vendor)

    def make_booking(self, service, status_value):
        start_at = timezone.now() + timedelta(days=5)
        return Booking.objects.create(
            customer=self.customer,
            service=service,
            start_at=start_at,
            end_at=start_at + timedelta(hours=1),
            status=status_value,
        )

    def ids(self, response):
        return {row["booking_id"] for row in response.data}

    def test_no_filters_returns_all_own_bookings(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.ids(response),
            {
                self.grooming_pending.pk,
                self.grooming_done.pk,
                self.walk_pending.pk,
            },
        )

    def test_business_filter_returns_only_that_business(self):
        response = self.client.get(self.url, {"business": str(self.grooming.pk)})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.ids(response), {self.grooming_pending.pk, self.grooming_done.pk}
        )

    def test_status_filter_returns_only_that_status(self):
        response = self.client.get(self.url, {"status": "pending"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self.ids(response), {self.grooming_pending.pk, self.walk_pending.pk}
        )

    def test_business_and_status_filters_combine(self):
        response = self.client.get(
            self.url, {"business": str(self.grooming.pk), "status": "completed"}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.ids(response), {self.grooming_done.pk})

    def test_business_with_no_bookings_returns_empty_list(self):
        quiet = make_business(self.vendor, name="Quiet Co")

        response = self.client.get(self.url, {"business": str(quiet.pk)})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(list(response.data), [])

    def test_another_vendors_business_is_not_found(self):
        response = self.client.get(self.url, {"business": str(self.foreign.pk)})

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_malformed_business_id_is_rejected(self):
        response = self.client.get(self.url, {"business": "not-a-uuid"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_status_is_rejected(self):
        response = self.client.get(self.url, {"status": "bogus"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
