from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from bookings.tests.helpers import add_slot, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user
from services.models import Service


class WeeklyHoursApiTests(TestCase):
    def setUp(self):
        vendor = make_user("hours_vendor", User.Role.VENDOR)
        business = make_business(vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])
        self.service = make_service(business, duration=60)
        self.client = APIClient()

    def get(self, service_id=None):
        return self.client.get(
            f"/api/services/{service_id or self.service.pk}/weekly-hours/"
        )

    def test_all_seven_days_with_windows_as_hh_mm(self):
        add_slot(self.service, weekday=0, start_hour=9, end_hour=17)
        add_slot(self.service, weekday=2, start_hour=14, end_hour=18)
        add_slot(self.service, weekday=2, start_hour=9, end_hour=12)

        response = self.get()
        self.assertEqual(response.status_code, 200)
        body = response.json()

        self.assertEqual(body["service_id"], self.service.pk)
        self.assertEqual(body["timezone"], "Africa/Kampala")
        self.assertEqual(body["duration"], 60)
        days = body["weekly_hours"]
        self.assertEqual([d["weekday"] for d in days], [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(
            days[0]["windows"], [{"start_time": "09:00", "end_time": "17:00"}]
        )
        self.assertEqual(
            days[2]["windows"],
            [
                {"start_time": "09:00", "end_time": "12:00"},
                {"start_time": "14:00", "end_time": "18:00"},
            ],
        )
        for closed in (1, 3, 4, 5, 6):
            self.assertEqual(days[closed]["windows"], [])

    def test_service_without_hours_returns_seven_empty_days(self):
        days = self.get().json()["weekly_hours"]
        self.assertEqual(len(days), 7)
        self.assertTrue(all(d["windows"] == [] for d in days))

    def test_unavailable_service_still_shows_its_configured_hours(self):
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.service.availability_status = Service.AvailabilityStatus.UNAVAILABLE
        self.service.save(update_fields=["availability_status"])
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["weekly_hours"][0]["windows"]), 1)

    def test_unknown_service_is_a_404(self):
        self.assertEqual(self.get(service_id=999999).status_code, 404)

    def test_service_that_is_not_approved_is_a_404(self):
        self.service.approved = False
        self.service.save(update_fields=["approved"])
        self.assertEqual(self.get().status_code, 404)
