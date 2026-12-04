import io
import json
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from businesses.models import Business
from categories.models import Category
from services.models import AvailabilitySlot, Service

User = get_user_model()
TEST_MEDIA_ROOT = tempfile.mkdtemp()
TEST_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


def make_image():
    buffer = io.BytesIO()
    Image.new("RGB", (10, 10), "teal").save(buffer, format="PNG")
    return SimpleUploadedFile(
        "service.png",
        buffer.getvalue(),
        content_type="image/png",
    )


@override_settings(MEDIA_ROOT=TEST_MEDIA_ROOT, STORAGES=TEST_STORAGES)
class CreateServiceHoursTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA_ROOT, ignore_errors=True)

    def setUp(self):
        self.client = APIClient()
        self.vendor = User.objects.create_user(
            username="hours_vendor",
            email="hours-vendor@example.com",
            password="TestPassword123!",
            role=User.Role.VENDOR,
        )
        self.business = Business.objects.create(
            vendor=self.vendor,
            name="Hours Shop",
            description="Pet care",
            contact="+256700123456",
            email="hours-shop@example.com",
            address="Kampala Road",
            city_district="Kampala",
            business_type=Business.BusinessType.SERVICE_PROVIDER,
            verification_status=Business.VerificationStatus.APPROVED,
        )
        self.category = Category.objects.create(
            kind=Category.Kind.SERVICES,
            name="Hours Grooming",
        )
        self.url = reverse("service-create")
        self.payload = {
            "business": self.business.pk,
            "category": self.category.pk,
            "name": "Dog Grooming",
            "service_type": "Grooming",
            "description": "Bath and trim",
            "price": "30000.00",
            "duration": 60,
            "availability_status": "available",
        }
        self.client.force_authenticate(user=self.vendor)

    def post(self, windows, **extra):
        return self.client.post(
            self.url,
            {**self.payload, "availability": windows, **extra},
            format="json",
        )

    def assert_availability_error(self, response):
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("availability", response.data)

    def test_json_create_saves_service_and_all_hours(self):
        response = self.post([
            {"weekday": 0, "start_time": "09:00", "end_time": "17:00"},
            {"weekday": 1, "start_time": "09:00", "end_time": "12:00"},
            {"weekday": 1, "start_time": "14:00", "end_time": "18:00"},
        ])

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Service.objects.count(), 1)
        service = Service.objects.get()
        self.assertEqual(service.availability_slots.count(), 3)
        self.assertTrue(response.data["has_availability"])
        self.assertNotIn("availability", response.data)

    def test_multipart_create_parses_availability_json_string(self):
        response = self.client.post(
            self.url,
            {
                **self.payload,
                "image": make_image(),
                "availability": json.dumps([
                    {"weekday": 0, "start_time": "09:00", "end_time": "17:00"},
                ]),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(AvailabilitySlot.objects.count(), 1)
        self.assertTrue(Service.objects.get().image)

    def test_missing_availability_is_rejected(self):
        response = self.client.post(self.url, self.payload, format="json")
        self.assert_availability_error(response)

    def test_empty_availability_is_rejected(self):
        self.assert_availability_error(self.post([]))

    def test_more_than_three_windows_per_day_is_rejected(self):
        self.assert_availability_error(self.post([
            {"weekday": 0, "start_time": "08:00", "end_time": "09:00"},
            {"weekday": 0, "start_time": "10:00", "end_time": "11:00"},
            {"weekday": 0, "start_time": "12:00", "end_time": "13:00"},
            {"weekday": 0, "start_time": "14:00", "end_time": "15:00"},
        ]))

    def test_overlapping_windows_are_rejected(self):
        self.assert_availability_error(self.post([
            {"weekday": 0, "start_time": "09:00", "end_time": "12:00"},
            {"weekday": 0, "start_time": "11:00", "end_time": "14:00"},
        ]))

    def test_back_to_back_windows_are_allowed(self):
        response = self.post([
            {"weekday": 0, "start_time": "09:00", "end_time": "10:00"},
            {"weekday": 0, "start_time": "10:00", "end_time": "11:00"},
        ])
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(AvailabilitySlot.objects.count(), 2)

    def test_window_shorter_than_service_duration_is_rejected(self):
        self.assert_availability_error(self.post([
            {"weekday": 0, "start_time": "09:00", "end_time": "09:59"},
        ]))

    def test_start_after_end_is_rejected(self):
        self.assert_availability_error(self.post([
            {"weekday": 0, "start_time": "12:00", "end_time": "11:00"},
        ]))

    def test_invalid_weekday_time_and_shape_are_rejected(self):
        invalid_windows = (
            [{"weekday": 7, "start_time": "09:00", "end_time": "17:00"}],
            [{"weekday": 0, "start_time": "9am", "end_time": "17:00"}],
            ["not an object"],
            [{"weekday": "0", "start_time": "09:00", "end_time": "17:00"}],
            [{"weekday": True, "start_time": "09:00", "end_time": "17:00"}],
            [{"weekday": 0, "start_time": 900, "end_time": "17:00"}],
            [{"weekday": 0, "start_time": None, "end_time": "17:00"}],
            [{"weekday": 0, "start_time": "09:00"}],
            {"weekday": 0, "start_time": "09:00", "end_time": "17:00"},
        )
        for windows in invalid_windows:
            with self.subTest(windows=windows):
                self.assert_availability_error(self.post(windows))

    def test_failed_create_does_not_create_service_or_slots(self):
        response = self.post([
            {"weekday": 0, "start_time": "09:00", "end_time": "09:30"},
        ])
        self.assert_availability_error(response)
        self.assertFalse(Service.objects.exists())
        self.assertFalse(AvailabilitySlot.objects.exists())

    def test_vendor_list_has_false_for_service_without_slots(self):
        service = Service.objects.create(
            business=self.business,
            category=self.category,
            name="Existing Service",
            service_type="Grooming",
            description="Bath and trim",
            price="30000.00",
            duration=60,
        )
        response = self.client.get(self.url)
        item = next(
            row for row in response.data if row["service_id"] == service.pk
        )
        self.assertFalse(item["has_availability"])

    def test_multipart_availability_that_is_not_json_is_rejected(self):
        response = self.client.post(
            self.url,
            {**self.payload, "availability": "not json"},
            format="multipart",
        )
        self.assert_availability_error(response)
        self.assertFalse(Service.objects.exists())

    def test_bad_time_gives_a_readable_message(self):
        response = self.post([
            {"weekday": 0, "start_time": "9am", "end_time": "17:00"},
        ])
        self.assert_availability_error(response)
        self.assertEqual(
            str(response.data["availability"][0]),
            "Times must be in HH:MM format.",
        )
