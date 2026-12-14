from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from categories.models import Category
from services.models import Service
from services.tests.test_admin_create_service import make_business, make_user


class AdminCreatedServiceVisibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendor = make_user("adm_vis_vendor", User.Role.VENDOR)
        cls.admin = make_user("adm_vis_admin", User.Role.ADMIN)
        # No BusinessCategory row on purpose: the public list does not need one.
        cls.business = make_business(cls.vendor, 11)
        cls.category = Category.objects.create(
            name="Admin Visibility Grooming", kind=Category.Kind.SERVICES
        )

    def setUp(self):
        self.client = APIClient()

    def payload(self, name):
        return {
            "business": str(self.business.pk),
            "category": self.category.pk,
            "name": name,
            "service_type": "Grooming",
            "description": f"{name} service",
            "price": "30000",
            "duration": 60,
            "availability": [
                {"weekday": 0, "start_time": "09:00", "end_time": "12:00"}
            ],
        }

    def public_ids(self):
        response = self.client.get(reverse("service-public-list"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [item["service_id"] for item in response.data["results"]]

    def test_admin_created_service_is_public_immediately(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            reverse("service-admin-create"), self.payload("Admin Groom"), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.client.force_authenticate(None)
        self.assertIn(response.data["service_id"], self.public_ids())

    def test_vendor_created_service_stays_hidden_until_approved(self):
        self.client.force_authenticate(self.vendor)
        response = self.client.post(
            reverse("service-create"), self.payload("Vendor Groom"), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        service = Service.objects.get(pk=response.data["service_id"])
        self.assertFalse(service.approved)

        self.client.force_authenticate(None)
        self.assertNotIn(service.pk, self.public_ids())
