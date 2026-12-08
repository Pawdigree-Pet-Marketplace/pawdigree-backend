from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from support.models import SupportRequest
from support.services import (
    change_support_request_status,
    create_support_request,
)


class SupportRequesterAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = cls.make_user(
            "support_api_customer", User.Role.CUSTOMER
        )
        cls.other_customer = cls.make_user(
            "support_api_other_customer", User.Role.CUSTOMER
        )
        cls.vendor = cls.make_user("support_api_vendor", User.Role.VENDOR)
        cls.other_vendor = cls.make_user(
            "support_api_other_vendor", User.Role.VENDOR
        )
        cls.admin = cls.make_user("support_api_admin", User.Role.ADMIN)
        cls.system_admin = cls.make_user(
            "support_api_system_admin", User.Role.SYSTEM_ADMIN
        )

    @staticmethod
    def make_user(username, role):
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="TestPassword123!",
            role=role,
        )

    def setUp(self):
        self.client = APIClient()
        self.list_url = reverse("support-request-list")

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def create_request(self, requester, category, subject="Support question"):
        return create_support_request(
            requester=requester,
            category=category,
            subject=subject,
            description="Please help me with this request.",
        )

    def detail_url(self, support_request):
        return reverse(
            "support-request-detail",
            kwargs={"request_id": support_request.request_id},
        )

    def test_customer_can_create_support_request(self):
        self.authenticate(self.customer)

        response = self.client.post(
            self.list_url,
            {
                "category": SupportRequest.Category.PET_ADOPTION,
                "subject": "Adoption question",
                "description": "I have a question about adopting a pet.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        support_request = SupportRequest.objects.get()
        self.assertEqual(support_request.requester, self.customer)
        self.assertEqual(
            support_request.requester_type,
            SupportRequest.RequesterType.CUSTOMER,
        )
        self.assertEqual(support_request.status, SupportRequest.Status.OPEN)
        self.assertEqual(response.data["ticket_reference"], support_request.ticket_reference)

    def test_vendor_can_create_support_request(self):
        self.authenticate(self.vendor)

        response = self.client.post(
            self.list_url,
            {
                "category": SupportRequest.Category.PET_LISTINGS,
                "subject": "Listing question",
                "description": "I need help with one of my pet listings.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        support_request = SupportRequest.objects.get()
        self.assertEqual(support_request.requester, self.vendor)
        self.assertEqual(
            support_request.requester_type,
            SupportRequest.RequesterType.VENDOR,
        )
        self.assertEqual(support_request.status, SupportRequest.Status.OPEN)

    def test_anonymous_user_cannot_create_support_request(self):
        response = self.client.post(
            self.list_url,
            {
                "category": SupportRequest.Category.PET_ADOPTION,
                "subject": "Question",
                "description": "Please help.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(SupportRequest.objects.count(), 0)

    def test_anonymous_user_cannot_list_support_requests(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_category_must_match_authenticated_requester_role(self):
        for user, category in (
            (self.customer, SupportRequest.Category.PET_LISTINGS),
            (self.vendor, SupportRequest.Category.ACCOUNT_PROFILE),
        ):
            with self.subTest(role=user.role, category=category):
                self.authenticate(user)
                response = self.client.post(
                    self.list_url,
                    {
                        "category": category,
                        "subject": "Wrong category",
                        "description": "This category is for the other role.",
                    },
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
        self.assertEqual(SupportRequest.objects.count(), 0)

    def test_create_rejects_protected_or_identity_fields(self):
        self.authenticate(self.customer)

        for field, value in (
            ("requester", self.other_customer.pk),
            ("requester_type", SupportRequest.RequesterType.VENDOR),
            ("ticket_reference", "SUP-CLIENT1"),
            ("assigned_to", self.admin.pk),
            ("status", SupportRequest.Status.CLOSED),
        ):
            with self.subTest(field=field):
                response = self.client.post(
                    self.list_url,
                    {
                        "category": SupportRequest.Category.PET_ADOPTION,
                        "subject": "Protected field attempt",
                        "description": "The server must derive protected fields.",
                        field: value,
                    },
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )
        self.assertEqual(SupportRequest.objects.count(), 0)

    def test_admin_cannot_use_requester_support_endpoints(self):
        for admin in (self.admin, self.system_admin):
            with self.subTest(role=admin.role):
                self.authenticate(admin)
                response = self.client.get(self.list_url)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_customers_and_vendors_only_list_their_own_requests(self):
        own_customer_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        self.create_request(
            self.other_customer,
            SupportRequest.Category.ACCOUNT_PROFILE,
            "Other customer's request",
        )
        own_vendor_request = self.create_request(
            self.vendor, SupportRequest.Category.PET_LISTINGS
        )
        self.create_request(
            self.other_vendor,
            SupportRequest.Category.ACCOUNT_VERIFICATION,
            "Other vendor's request",
        )

        for user, expected_request in (
            (self.customer, own_customer_request),
            (self.vendor, own_vendor_request),
        ):
            with self.subTest(role=user.role):
                self.authenticate(user)
                response = self.client.get(self.list_url)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data["count"], 1)
                self.assertEqual(
                    response.data["results"][0]["request_id"],
                    str(expected_request.request_id),
                )

    def test_request_detail_is_owner_scoped(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        self.authenticate(self.customer)

        response = self.client.get(self.detail_url(support_request))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["request_id"], str(support_request.pk))
        self.assertEqual(response.data["ticket_reference"], support_request.ticket_reference)

        self.authenticate(self.other_customer)
        forbidden_response = self.client.get(self.detail_url(support_request))
        self.assertEqual(forbidden_response.status_code, status.HTTP_404_NOT_FOUND)

    def test_vendor_cannot_retrieve_customer_request(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        vendor_request = self.create_request(
            self.vendor, SupportRequest.Category.PET_LISTINGS
        )
        other_vendor_request = self.create_request(
            self.other_vendor,
            SupportRequest.Category.ACCOUNT_VERIFICATION,
            "Other vendor request",
        )
        self.authenticate(self.vendor)

        detail_response = self.client.get(self.detail_url(support_request))
        other_vendor_response = self.client.get(self.detail_url(other_vendor_request))
        own_vendor_response = self.client.get(self.detail_url(vendor_request))

        self.assertEqual(detail_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(other_vendor_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(own_vendor_response.status_code, status.HTTP_200_OK)

    def test_customer_cannot_retrieve_vendor_request(self):
        vendor_request = self.create_request(
            self.vendor, SupportRequest.Category.PET_LISTINGS
        )
        self.authenticate(self.customer)

        response = self.client.get(self.detail_url(vendor_request))

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_request_list_filters_by_status_category_and_search(self):
        matching = self.create_request(
            self.customer,
            SupportRequest.Category.PET_ADOPTION,
            "Help with adoption details",
        )
        change_support_request_status(
            request_id=matching.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.IN_PROGRESS,
        )
        self.create_request(
            self.customer,
            SupportRequest.Category.ACCOUNT_PROFILE,
            "Profile help",
        )
        self.authenticate(self.customer)

        response = self.client.get(
            self.list_url,
            {
                "status": SupportRequest.Status.IN_PROGRESS,
                "category": SupportRequest.Category.PET_ADOPTION,
                "search": matching.ticket_reference.lower(),
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["ticket_reference"],
            matching.ticket_reference,
        )

        subject_search = self.client.get(
            self.list_url,
            {"search": "profile help"},
        )
        self.assertEqual(subject_search.status_code, status.HTTP_200_OK)
        self.assertEqual(subject_search.data["count"], 1)
        self.assertEqual(
            subject_search.data["results"][0]["subject"],
            "Profile help",
        )

    def test_invalid_request_filters_are_rejected(self):
        self.authenticate(self.customer)

        for params in (
            {"status": "NOT_A_STATUS"},
            {"category": SupportRequest.Category.PET_LISTINGS},
        ):
            with self.subTest(params=params):
                response = self.client.get(self.list_url, params)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_request_list_uses_page_number_pagination(self):
        self.create_request(
            self.customer,
            SupportRequest.Category.PET_ADOPTION,
            "First paginated request",
        )
        self.create_request(
            self.customer,
            SupportRequest.Category.ACCOUNT_PROFILE,
            "Second paginated request",
        )
        self.authenticate(self.customer)

        response = self.client.get(self.list_url, {"page_size": 1})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertIsNotNone(response.data["next"])

