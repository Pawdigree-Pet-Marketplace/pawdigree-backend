from datetime import datetime, timedelta

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from bookings.availability import booking_tz
from bookings.models import Booking
from bookings.tests.helpers import add_slot, at, future_date, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user
from services.models import Service


class RangeAvailabilityApiTests(TestCase):
    def setUp(self):
        vendor = make_user("rangeapi_vendor", User.Role.VENDOR)
        self.customer = make_user("rangeapi_customer", User.Role.CUSTOMER)
        business = make_business(vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])
        self.service = make_service(business, duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)
        self.today = datetime.now(booking_tz()).date()
        self.client = APIClient()

    def get(self, params, service_id=None):
        url = f"/api/bookings/services/{service_id or self.service.pk}/availability/"
        return self.client.get(url, params)

    def span(self, first, last):
        return {"from": first.isoformat(), "to": last.isoformat()}

    def test_public_response_shape_and_times(self):
        Booking.objects.create(
            customer=self.customer, service=self.service,
            start_at=at(self.day, 9), end_at=at(self.day, 10),
            status=Booking.Status.PENDING,
        )
        Booking.objects.create(
            customer=self.customer, service=self.service,
            start_at=at(self.day, 10), end_at=at(self.day, 11),
            status=Booking.Status.ACCEPTED,
        )
        response = self.get(self.span(self.day, self.day + timedelta(days=6)))
        self.assertEqual(response.status_code, 200)
        body = response.json()

        self.assertEqual(body["service_id"], self.service.pk)
        self.assertEqual(body["timezone"], "Africa/Kampala")
        self.assertEqual(body["duration"], 60)
        self.assertEqual(len(body["days"]), 7)
        first = body["days"][0]
        self.assertEqual(first["date"], self.day.isoformat())
        self.assertEqual(first["times"], [at(self.day, 11).isoformat()])
        self.assertEqual(first["pending_times"], [at(self.day, 9).isoformat()])
        self.assertTrue(first["times"][0].endswith("+03:00"))
        self.assertEqual(body["days"][1]["times"], [])

    def test_from_in_the_past_starts_today(self):
        response = self.get(
            self.span(self.today - timedelta(days=5), self.today + timedelta(days=2))
        )
        self.assertEqual(response.status_code, 200)
        days = response.json()["days"]
        self.assertEqual(len(days), 3)
        self.assertEqual(days[0]["date"], self.today.isoformat())

    def test_range_entirely_in_the_past_returns_no_days(self):
        response = self.get(
            self.span(self.today - timedelta(days=10), self.today - timedelta(days=3))
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["days"], [])

    def test_reversed_range_is_a_400(self):
        response = self.get(self.span(self.day + timedelta(days=3), self.day))
        self.assertEqual(response.status_code, 400)
        self.assertIn("to", response.json())

    def test_62_days_is_allowed_and_63_is_not(self):
        ok = self.get(self.span(self.day, self.day + timedelta(days=61)))
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(len(ok.json()["days"]), 62)

        too_long = self.get(self.span(self.day, self.day + timedelta(days=62)))
        self.assertEqual(too_long.status_code, 400)
        self.assertIn("to", too_long.json())

    def test_missing_or_invalid_dates_are_a_400(self):
        missing = self.get({"to": self.day.isoformat()})
        self.assertEqual(missing.status_code, 400)
        self.assertIn("from", missing.json())

        invalid = self.get({"from": "03-12-2026", "to": self.day.isoformat()})
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("from", invalid.json())

    def test_unknown_service_is_a_404(self):
        response = self.get(self.span(self.day, self.day), service_id=999999)
        self.assertEqual(response.status_code, 404)

    def test_service_that_is_not_approved_is_a_404(self):
        self.service.approved = False
        self.service.save(update_fields=["approved"])
        response = self.get(self.span(self.day, self.day))
        self.assertEqual(response.status_code, 404)

    def test_unavailable_service_returns_empty_times_for_every_date(self):
        self.service.availability_status = Service.AvailabilityStatus.UNAVAILABLE
        self.service.save(update_fields=["availability_status"])
        response = self.get(self.span(self.day, self.day + timedelta(days=6)))
        self.assertEqual(response.status_code, 200)
        days = response.json()["days"]
        self.assertEqual(len(days), 7)
        for day in days:
            self.assertEqual(day["times"], [])
            self.assertEqual(day["pending_times"], [])
