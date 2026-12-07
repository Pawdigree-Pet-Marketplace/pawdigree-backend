from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from bookings.tests.helpers import add_slot, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user


class HiddenWithoutHoursTests(TestCase):
    def setUp(self):
        vendor = make_user("nohours_vendor", User.Role.VENDOR)
        business = make_business(vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])
        # make_service creates no windows.
        self.service = make_service(business, duration=60)
        self.client = APIClient()

    def public_ids(self):
        response = self.client.get(reverse("service-public-list"))
        return [item["service_id"] for item in response.data["results"]]

    def detail(self):
        return self.client.get(
            reverse("service-public-detail", kwargs={"pk": self.service.pk})
        )

    def weekly_hours(self):
        return self.client.get(f"/api/services/{self.service.pk}/weekly-hours/")

    def test_service_without_windows_is_hidden_everywhere(self):
        self.assertNotIn(self.service.pk, self.public_ids())
        self.assertEqual(self.detail().status_code, 404)
        self.assertEqual(self.weekly_hours().status_code, 404)

    def test_service_is_visible_once_a_window_is_added(self):
        add_slot(self.service, weekday=0, start_hour=9, end_hour=17)

        self.assertIn(self.service.pk, self.public_ids())
        self.assertEqual(self.detail().status_code, 200)
        self.assertEqual(self.weekly_hours().status_code, 200)

    def test_service_with_several_windows_is_listed_once(self):
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        add_slot(self.service, weekday=0, start_hour=14, end_hour=17)
        add_slot(self.service, weekday=2, start_hour=9, end_hour=12)

        self.assertEqual(self.public_ids().count(self.service.pk), 1)
