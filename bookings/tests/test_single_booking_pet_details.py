from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from bookings.models import Booking
from bookings.tests.helpers import add_slot, at, future_date, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user

SYMPTOMS_REQUIRED = "Describe the signs and symptoms for this service."


class SinglePetDetailsTests(TestCase):
    def setUp(self):
        vendor = make_user("single_pet_vendor", User.Role.VENDOR)
        customer = make_user("single_pet_customer", User.Role.CUSTOMER)
        business = make_business(vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])
        self.service = make_service(business, duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)
        self.url = reverse("booking-create")
        self.client = APIClient()
        self.client.force_authenticate(customer)

    def post(self, **extra):
        body = {
            "service": self.service.pk,
            "start_at": at(self.day, 9).isoformat(),
        }
        body.update(extra)
        return self.client.post(self.url, body, format="json")

    def saved(self, response):
        return Booking.objects.get(pk=response.json()["booking_id"])

    def make_vet_service(self):
        category = self.service.category
        category.requires_health_details = True
        category.save(update_fields=["requires_health_details"])

    def test_request_without_pet_fields_is_refused(self):
        response = self.post()

        self.assertEqual(response.status_code, 400)
        self.assertIn("pet_type", response.json())
        self.assertIn("pet_age_months", response.json())
        self.assertEqual(Booking.objects.count(), 0)

    def test_pet_fields_are_saved_on_the_booking(self):
        response = self.post(
            pet_type="cat", pet_name="Mia", pet_breed="Siamese", pet_age_months=8
        )

        self.assertEqual(response.status_code, 201)
        booking = self.saved(response)
        self.assertEqual(booking.pet_type, "cat")
        self.assertEqual(booking.pet_name, "Mia")
        self.assertEqual(booking.pet_breed, "Siamese")
        self.assertEqual(booking.pet_age_months, 8)

    def test_sending_any_pet_field_applies_the_full_rules(self):
        response = self.post(pet_name="Mia")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["pet_type"], ["This field is required."])
        self.assertEqual(
            response.json()["pet_age_months"], ["This field is required."]
        )
        self.assertEqual(Booking.objects.count(), 0)

    def test_health_service_needs_symptoms_once_pet_fields_are_sent(self):
        self.make_vet_service()

        response = self.post(pet_type="dog", pet_age_months=24)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["symptoms"], [SYMPTOMS_REQUIRED])
        self.assertEqual(Booking.objects.count(), 0)

    def test_symptoms_are_saved_for_a_health_service(self):
        self.make_vet_service()

        response = self.post(
            pet_type="dog", pet_age_months=24, symptoms="Not eating since Monday"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.saved(response).symptoms, "Not eating since Monday")

    def test_symptoms_are_ignored_for_other_services(self):
        response = self.post(
            pet_type="dog", pet_age_months=24, symptoms="Not eating since Monday"
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.saved(response).symptoms, "")

    def test_health_service_without_any_pet_field_is_refused(self):
        self.make_vet_service()

        response = self.post()

        self.assertEqual(response.status_code, 400)
        for field in ("pet_type", "pet_age_months", "symptoms"):
            self.assertIn(field, response.json())
        self.assertEqual(Booking.objects.count(), 0)
