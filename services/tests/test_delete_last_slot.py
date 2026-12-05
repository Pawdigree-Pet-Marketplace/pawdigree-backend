from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from bookings.tests.helpers import add_slot, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user
from services.models import AvailabilitySlot

LAST_SLOT_MESSAGE = "A service must keep at least one opening-hours window."


class DeleteLastSlotTests(TestCase):
    def setUp(self):
        self.vendor = make_user("slot_vendor", User.Role.VENDOR)
        business = make_business(self.vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])
        self.service = make_service(business, duration=60)
        self.client = APIClient()
        self.client.force_authenticate(self.vendor)

    def delete(self, slot, service=None):
        service = service or self.service
        url = reverse(
            "service-slot-detail",
            kwargs={"service_id": service.pk, "pk": slot.pk},
        )
        return self.client.delete(url)

    def test_deleting_the_only_slot_is_rejected(self):
        slot = add_slot(self.service, weekday=0, start_hour=9, end_hour=17)

        response = self.delete(slot)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], LAST_SLOT_MESSAGE)
        self.assertTrue(AvailabilitySlot.objects.filter(pk=slot.pk).exists())

    def test_deleting_one_of_two_slots_works(self):
        first = add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        second = add_slot(self.service, weekday=0, start_hour=14, end_hour=17)

        response = self.delete(first)

        self.assertEqual(response.status_code, 204)
        self.assertFalse(AvailabilitySlot.objects.filter(pk=first.pk).exists())
        self.assertTrue(AvailabilitySlot.objects.filter(pk=second.pk).exists())

    def test_last_remaining_slot_cannot_be_deleted_after_the_first_goes(self):
        first = add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        second = add_slot(self.service, weekday=1, start_hour=9, end_hour=12)

        self.assertEqual(self.delete(first).status_code, 204)
        response = self.delete(second)

        self.assertEqual(response.status_code, 400)
        self.assertTrue(AvailabilitySlot.objects.filter(pk=second.pk).exists())

    def test_other_vendors_slot_is_404_and_untouched(self):
        slot = add_slot(self.service, weekday=0, start_hour=9, end_hour=17)
        other = make_user("slot_vendor_2", User.Role.VENDOR)
        self.client.force_authenticate(other)

        response = self.delete(slot)

        self.assertEqual(response.status_code, 404)
        self.assertTrue(AvailabilitySlot.objects.filter(pk=slot.pk).exists())

    def test_slot_of_a_different_service_in_the_url_is_404(self):
        slot = add_slot(self.service, weekday=0, start_hour=9, end_hour=17)
        other_service = make_service(self.service.business, name="Nail Trim")
        add_slot(other_service, weekday=0, start_hour=9, end_hour=17)

        response = self.delete(slot, service=other_service)

        self.assertEqual(response.status_code, 404)
        self.assertTrue(AvailabilitySlot.objects.filter(pk=slot.pk).exists())
