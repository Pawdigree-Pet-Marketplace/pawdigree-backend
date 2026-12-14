from unittest import mock

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditLog
from businesses.models import Business
from categories.models import Category
from services.models import Service
from services.notifications import notify_service_added_by_admin


def make_user(name, role):
    return User.objects.create_user(
        username=name,
        email=f"{name}@example.com",
        password="test-password-123",
        role=role,
    )


def make_business(vendor, number, **overrides):
    values = {
        "vendor": vendor,
        "name": f"Admin Create Business {number}",
        "description": "Admin create test",
        "contact": f"+25670000{number:04d}",
        "email": f"admin-create-{number}@example.com",
        "address": "Kampala",
        "city_district": "Central",
        "business_type": Business.BusinessType.SERVICE_PROVIDER,
        "verification_status": Business.VerificationStatus.APPROVED,
    }
    values.update(overrides)
    return Business.objects.create(**values)


class AdminCreateServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.vendor = make_user("adm_create_vendor", User.Role.VENDOR)
        cls.admin = make_user("adm_create_admin", User.Role.ADMIN)
        cls.system_admin = make_user("adm_create_sysadmin", User.Role.SYSTEM_ADMIN)
        cls.customer = make_user("adm_create_customer", User.Role.CUSTOMER)
        cls.business = make_business(cls.vendor, 1)
        cls.category = Category.objects.create(
            name="Admin Create Grooming", kind=Category.Kind.SERVICES
        )
        cls.url = reverse("service-admin-create")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def payload(self, **overrides):
        data = {
            "business": str(self.business.pk),
            "category": self.category.pk,
            "name": "Full Groom",
            "service_type": "Grooming",
            "description": "Bath, trim and nail clip.",
            "price": "30000",
            "duration": 60,
            "availability": [
                {"weekday": 0, "start_time": "09:00", "end_time": "12:00"}
            ],
        }
        data.update(overrides)
        return data

    def post(self, **overrides):
        return self.client.post(self.url, self.payload(**overrides), format="json")

    # --- who can use it ---------------------------------------------------
    def test_admin_creates_an_approved_service_for_another_vendor(self):
        response = self.post()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        service = Service.objects.get()
        self.assertEqual(service.business, self.business)
        self.assertTrue(service.approved)
        self.assertEqual(service.reviewed_by, self.admin)
        self.assertIsNotNone(service.reviewed_at)
        self.assertEqual(service.rejection_reason, "")
        self.assertTrue(service.is_active)
        self.assertTrue(response.data["approved"])

    def test_system_admin_can_create_too(self):
        self.client.force_authenticate(self.system_admin)

        response = self.post()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Service.objects.get().reviewed_by, self.system_admin)

    def test_vendor_customer_and_anonymous_are_refused(self):
        self.client.force_authenticate(self.vendor)
        self.assertEqual(self.post().status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.customer)
        self.assertEqual(self.post().status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(None)
        self.assertEqual(self.post().status_code, status.HTTP_401_UNAUTHORIZED)

        self.assertFalse(Service.objects.exists())

    # --- which businesses are eligible ------------------------------------
    def test_inactive_business_is_rejected(self):
        business = make_business(self.vendor, 2, is_active=False)

        response = self.post(business=str(business.pk))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("business", response.data)
        self.assertFalse(Service.objects.exists())

    def test_unapproved_business_is_rejected(self):
        not_approved = next(
            value
            for value in Business.VerificationStatus.values
            if value != Business.VerificationStatus.APPROVED
        )
        business = make_business(self.vendor, 3, verification_status=not_approved)

        response = self.post(business=str(business.pk))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("business", response.data)

    def test_business_that_is_not_pet_services_is_rejected(self):
        business = make_business(
            self.vendor, 4, business_type=Business.BusinessType.PRODUCT_SELLER
        )

        response = self.post(business=str(business.pk))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("business", response.data)

    def test_unknown_business_is_rejected(self):
        response = self.post(business="00000000-0000-0000-0000-000000000000")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("business", response.data)

    # --- the same service rules as a vendor create -------------------------
    def test_availability_is_required_and_slots_are_created(self):
        response = self.client.post(
            self.url,
            {k: v for k, v in self.payload().items() if k != "availability"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("availability", response.data)

        response = self.post()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Service.objects.get().availability_slots.count(), 1)

    def test_window_shorter_than_the_duration_is_rejected(self):
        response = self.post(
            availability=[{"weekday": 0, "start_time": "09:00", "end_time": "09:30"}]
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("availability", response.data)

    def test_invalid_category_is_rejected(self):
        inactive = Category.objects.create(
            name="Admin Create Inactive", kind=Category.Kind.SERVICES, is_active=False
        )

        self.assertEqual(
            self.post(category=inactive.pk).status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.post(category=999999).status_code, status.HTTP_400_BAD_REQUEST
        )

    def test_negative_price_and_zero_duration_are_rejected(self):
        self.assertEqual(
            self.post(price="-1").status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(
            self.post(duration=0).status_code, status.HTTP_400_BAD_REQUEST
        )

    # --- audit and notification -------------------------------------------
    def test_creation_is_audit_logged(self):
        self.post()

        self.assertEqual(
            AuditLog.objects.filter(action="service.admin_created").count(), 1
        )

    def test_vendor_is_notified_after_the_service_is_saved(self):
        with mock.patch(
            "services.views.notify_service_added_by_admin"
        ) as notify, self.captureOnCommitCallbacks(execute=True):
            response = self.post()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        notify.assert_called_once()
        self.assertEqual(notify.call_args.args[0].pk, Service.objects.get().pk)

    def test_vendor_is_not_notified_when_validation_fails(self):
        with mock.patch(
            "services.views.notify_service_added_by_admin"
        ) as notify, self.captureOnCommitCallbacks(execute=True):
            response = self.post(price="-1")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        notify.assert_not_called()


class NotifyServiceAddedByAdminTests(TestCase):
    def test_message_goes_to_the_business_owner(self):
        vendor = make_user("adm_notify_vendor", User.Role.VENDOR)
        business = make_business(vendor, 5)
        service = Service.objects.create(
            business=business,
            name="Nail Clip",
            service_type="Grooming",
            description="Quick trim",
            price="5000",
            duration=30,
            approved=True,
        )

        with mock.patch("services.notifications.create_notification") as create, \
                mock.patch("services.notifications.send_mail") as send_mail:
            notify_service_added_by_admin(service)

        create.assert_called_once()
        self.assertEqual(create.call_args.kwargs["user"], vendor)
        self.assertIn("Nail Clip", create.call_args.kwargs["message"])
        self.assertIn(business.name, create.call_args.kwargs["message"])
        send_mail.assert_called_once()
        self.assertEqual(send_mail.call_args.args[3], [vendor.email])
