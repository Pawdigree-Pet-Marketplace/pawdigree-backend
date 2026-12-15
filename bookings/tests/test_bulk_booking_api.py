from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from bookings.models import Booking
from bookings.tests.helpers import add_slot, at, future_date, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user
from notification.models import Notification
from services.models import Service

URL = "/api/bookings/bulk/"


class BulkBookingApiTests(TestCase):
    def setUp(self):
        self.vendor = make_user("bulkapi_vendor", User.Role.VENDOR)
        self.customer = make_user("bulkapi_customer", User.Role.CUSTOMER)
        business = make_business(self.vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])
        self.service = make_service(business, duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)
        self.client = APIClient()
        self.client.force_authenticate(self.customer)

    def post(self, starts, **extra):
        payload = {
            "service": self.service.pk,
            "slots": [{"start_at": start.isoformat()} for start in starts],
            "pet_type": "dog",
            "pet_age_months": 24,
        }
        payload.update(extra)
        return self.client.post(URL, payload, format="json")

    def test_creates_a_group_of_pending_bookings(self):
        response = self.post([at(self.day, 9), at(self.day, 10)], notes="Nervous dog.")
        self.assertEqual(response.status_code, 201)
        body = response.json()

        self.assertEqual(body["slot_count"], 2)
        self.assertEqual(body["service"]["id"], self.service.pk)
        self.assertEqual(body["service"]["duration"], 60)
        self.assertEqual(Decimal(body["unit_price"]), Decimal(30000))
        self.assertEqual(Decimal(body["total_price"]), Decimal(60000))
        self.assertEqual(
            [b["start_at"] for b in body["bookings"]],
            [at(self.day, 9).isoformat(), at(self.day, 10).isoformat()],
        )
        self.assertTrue(body["bookings"][0]["end_at"].endswith("+03:00"))
        self.assertEqual({b["status"] for b in body["bookings"]}, {"pending"})

        saved = Booking.objects.filter(group_id=body["group_id"])
        self.assertEqual(saved.count(), 2)
        self.assertEqual({b.notes for b in saved}, {"Nervous dog."})
        self.assertEqual(
            {b.payment_method for b in saved}, {Booking.PaymentMethod.AT_VISIT}
        )
        self.assertEqual({b.payment_status for b in saved}, {Booking.PaymentStatus.UNPAID})

    def test_one_online_payment_method_applies_to_every_booking(self):
        self.service.allow_online_payment = True
        self.service.save(update_fields=["allow_online_payment"])

        response = self.post(
            [at(self.day, 9), at(self.day, 10)],
            payment_method=Booking.PaymentMethod.ONLINE,
            payment_status=Booking.PaymentStatus.PAID,
        )

        self.assertEqual(response.status_code, 201)
        bookings = Booking.objects.filter(group_id=response.json()["group_id"])
        self.assertEqual(bookings.count(), 2)
        self.assertEqual(
            {booking.payment_method for booking in bookings},
            {Booking.PaymentMethod.ONLINE},
        )
        self.assertEqual(
            {booking.payment_status for booking in bookings},
            {Booking.PaymentStatus.UNPAID},
        )

    def test_online_payment_is_rejected_when_service_disallows_it(self):
        self.service.allow_online_payment = False
        self.service.save(update_fields=["allow_online_payment"])

        response = self.post(
            [at(self.day, 9), at(self.day, 10)],
            payment_method=Booking.PaymentMethod.ONLINE,
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn(
            "Online payment is not available for this service.",
            str(response.json()),
        )
        self.assertEqual(Booking.objects.count(), 0)

    def test_unbookable_slot_returns_409_and_creates_nothing(self):
        response = self.post([at(self.day, 9), at(self.day, 15)])
        self.assertEqual(response.status_code, 409)
        slots = response.json()["slots"]
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["reason"], "outside_availability")
        self.assertEqual(Booking.objects.count(), 0)

    def test_empty_slots_is_a_400(self):
        response = self.post([])
        self.assertEqual(response.status_code, 400)
        self.assertIn("slots", response.json())

    def test_more_than_20_slots_is_a_400(self):
        starts = [at(self.day, 9) + timedelta(minutes=i) for i in range(21)]
        response = self.post(starts)
        self.assertEqual(response.status_code, 400)
        self.assertIn("20", str(response.json()["slots"]))
        self.assertEqual(Booking.objects.count(), 0)

    def test_more_than_7_different_days_is_a_400(self):
        starts = [at(self.day + timedelta(days=i), 9) for i in range(8)]
        response = self.post(starts)
        self.assertEqual(response.status_code, 400)
        self.assertIn(
            "You can book up to 7 different days in one request.",
            response.json()["slots"],
        )
        self.assertEqual(Booking.objects.count(), 0)

    def test_duplicate_slots_are_a_400(self):
        start = at(self.day, 9)
        response = self.post([start, start])
        self.assertEqual(response.status_code, 400)
        self.assertIn("slots", response.json())

    def test_notes_over_300_words_is_a_400(self):
        response = self.post([at(self.day, 9)], notes="word " * 301)
        self.assertEqual(response.status_code, 400)
        self.assertIn("notes", response.json())
        self.assertEqual(Booking.objects.count(), 0)

    def test_unknown_service_is_a_400(self):
        response = self.client.post(
            URL,
            {"service": 999999, "slots": [{"start_at": at(self.day, 9).isoformat()}]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("service", response.json())

    def test_vendor_gets_403(self):
        self.client.force_authenticate(self.vendor)
        response = self.post([at(self.day, 9)])
        self.assertEqual(response.status_code, 403)

    def test_anonymous_gets_401(self):
        self.client.force_authenticate(None)
        response = self.post([at(self.day, 9)])
        self.assertEqual(response.status_code, 401)

    def test_unavailable_service_returns_409(self):
        self.service.availability_status = Service.AvailabilityStatus.UNAVAILABLE
        self.service.save(update_fields=["availability_status"])
        response = self.post([at(self.day, 9)])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["slots"][0]["reason"], "service_unavailable")
        self.assertEqual(Booking.objects.count(), 0)

    def test_one_notification_each_for_vendor_and_customer_per_group(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.post(
                [at(self.day, 9), at(self.day, 10), at(self.day, 11)]
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Notification.objects.count(), 2)

    def test_conflict_sends_no_notifications(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.post([at(self.day, 9), at(self.day, 15)])
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Notification.objects.count(), 0)
