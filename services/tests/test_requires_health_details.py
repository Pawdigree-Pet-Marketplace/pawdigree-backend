from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from bookings.tests.helpers import add_slot, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user
from services.models import Service
from services.serializers import ServiceSerializer


class RequiresHealthDetailsTests(TestCase):
    def setUp(self):
        vendor = make_user("health_vendor", User.Role.VENDOR)
        business = make_business(vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])
        self.service = make_service(business, duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=17)
        self.client = APIClient()

    def set_flag(self, value):
        category = self.service.category
        category.requires_health_details = value
        category.save(update_fields=["requires_health_details"])

    def vendor_data(self):
        service = Service.objects.get(pk=self.service.pk)
        return ServiceSerializer(service).data

    def public_item(self):
        response = self.client.get(reverse("service-public-list"))
        (item,) = [
            row for row in response.data["results"]
            if row["service_id"] == self.service.pk
        ]
        return item

    def test_flag_is_false_by_default(self):
        self.assertIs(self.vendor_data()["requires_health_details"], False)
        self.assertIs(self.public_item()["requires_health_details"], False)

    def test_flag_follows_the_category(self):
        self.set_flag(True)

        self.assertIs(self.vendor_data()["requires_health_details"], True)
        self.assertIs(self.public_item()["requires_health_details"], True)

    def test_public_detail_shows_the_flag(self):
        self.set_flag(True)

        response = self.client.get(
            reverse("service-public-detail", kwargs={"pk": self.service.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertIs(response.data["requires_health_details"], True)

    def test_vendor_cannot_set_the_flag_through_the_service(self):
        serializer = ServiceSerializer(
            self.service, data={"requires_health_details": True}, partial=True
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("requires_health_details", serializer.validated_data)
