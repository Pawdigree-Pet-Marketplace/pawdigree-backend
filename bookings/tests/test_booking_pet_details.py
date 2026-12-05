from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from bookings.models import Booking
from bookings.tests.helpers import add_slot, at, future_date, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user

BULK_URL = "/api/bookings/bulk/"
SYMPTOMS_REQUIRED = "Describe the signs and symptoms for this service."


class BulkPetDetailsTests(TestCase):
    def setUp(self):
        vendor = make_user("pet_vendor", User.Role.VENDOR)
        customer = make_user("pet_customer", User.Role.CUSTOMER)
        business = make_business(vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])
        self.service = make_service(business, duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)
        self.client = APIClient()
        self.client.force_authenticate(customer)

    def body(self, **extra):
        body = {
            "service": self.service.pk,
            "slots": [
                {"start_at": at(self.day, 9).isoformat()},
                {"start_at": at(self.day, 10).isoformat()},
            ],
            "pet_type": "dog",
            "pet_age_months": 24,
        }
        body.update(extra)
        return body

    def post(self, body):
        return self.client.post(BULK_URL, body, format="json")

    def make_vet_service(self):
        category = self.service.category
        category.requires_health_details = True
        category.save(update_fields=["requires_health_details"])

    def test_pet_details_are_saved_on_every_booking_of_the_group(self):
        response = self.post(
            self.body(pet_name="Max", pet_breed="Labrador", pet_age_months=24)
        )

        self.assertEqual(response.status_code, 201)
        saved = Booking.objects.filter(group_id=response.json()["group_id"])
        self.assertEqual(saved.count(), 2)
        for booking in saved:
            self.assertEqual(booking.pet_type, "dog")
            self.assertEqual(booking.pet_name, "Max")
            self.assertEqual(booking.pet_breed, "Labrador")
            self.assertEqual(booking.pet_age_months, 24)
            self.assertEqual(booking.symptoms, "")

    def test_pet_type_and_age_are_required(self):
        body = self.body()
        del body["pet_type"]
        del body["pet_age_months"]

        response = self.post(body)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["pet_type"], ["This field is required."])
        self.assertEqual(
            response.json()["pet_age_months"], ["This field is required."]
        )
        self.assertEqual(Booking.objects.count(), 0)

    def test_unknown_pet_type_is_rejected(self):
        response = self.post(self.body(pet_type="dragon"))

        self.assertEqual(response.status_code, 400)
        self.assertIn("pet_type", response.json())

    def test_age_must_be_a_whole_number_from_1_to_600_months(self):
        for age in (0, 601, 2.5, "old"):
            with self.subTest(age=age):
                response = self.post(self.body(pet_age_months=age))
                self.assertEqual(response.status_code, 400)
                self.assertIn("pet_age_months", response.json())

    def test_name_and_breed_have_length_limits(self):
        response = self.post(self.body(pet_name="a" * 61, pet_breed="b" * 81))

        self.assertEqual(response.status_code, 400)
        self.assertIn("pet_name", response.json())
        self.assertIn("pet_breed", response.json())

    def test_health_service_needs_symptoms_and_errors_come_together(self):
        self.make_vet_service()
        body = self.body()
        del body["pet_type"]

        response = self.post(body)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["pet_type"], ["This field is required."])
        self.assertEqual(response.json()["symptoms"], [SYMPTOMS_REQUIRED])
        self.assertEqual(Booking.objects.count(), 0)

    def test_blank_symptoms_do_not_satisfy_a_health_service(self):
        self.make_vet_service()

        response = self.post(self.body(symptoms="   "))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["symptoms"], [SYMPTOMS_REQUIRED])

    def test_symptoms_are_saved_for_a_health_service(self):
        self.make_vet_service()

        response = self.post(self.body(symptoms="Limping on the left leg"))

        self.assertEqual(response.status_code, 201)
        saved = Booking.objects.filter(group_id=response.json()["group_id"])
        self.assertEqual(
            {b.symptoms for b in saved}, {"Limping on the left leg"}
        )

    def test_symptoms_are_ignored_for_other_services(self):
        response = self.post(self.body(symptoms="Limping on the left leg"))

        self.assertEqual(response.status_code, 201)
        saved = Booking.objects.filter(group_id=response.json()["group_id"])
        self.assertEqual({b.symptoms for b in saved}, {""})

    def test_symptoms_over_300_words_are_rejected(self):
        self.make_vet_service()

        response = self.post(self.body(symptoms=" ".join(["word"] * 301)))

        self.assertEqual(response.status_code, 400)
        self.assertIn("symptoms", response.json())

    def test_pet_errors_come_before_the_slots_are_checked(self):
        # 15:00 is outside the opening hours, which would be a 409 on its own.
        body = self.body(slots=[{"start_at": at(self.day, 15).isoformat()}])
        del body["pet_type"]

        response = self.post(body)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)
