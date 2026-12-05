from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from cart.tests.helpers import make_business, make_user
from categories.models import Category
from services.models import Service

LIST_URL = reverse("service-admin-list")
PENDING_URL = reverse("service-admin-pending")


class AdminServiceListTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = make_user("svc_list_admin", User.Role.ADMIN)
        self.vendor = make_user("svc_list_vendor", User.Role.VENDOR)
        self.customer = make_user("svc_list_customer", User.Role.CUSTOMER)
        self.business = make_business(self.vendor, name="Service List Business")
        self.category = Category.objects.create(
            name="Service List Grooming", kind=Category.Kind.SERVICES
        )
        # Created oldest to newest.
        self.pending = self.make_service("Pending service")
        self.approved = self.make_service(
            "Approved service", approved=True, reviewed_at=timezone.now()
        )
        self.rejected = self.make_service(
            "Rejected service",
            rejection_reason="The photos are blurry.",
            reviewed_at=timezone.now(),
        )
        self.removed = self.make_service("Removed service", is_active=False)
        self.client.force_authenticate(self.admin)

    def make_service(self, name, **extra):
        return Service.objects.create(
            business=self.business,
            category=self.category,
            name=name,
            service_type="Grooming",
            description=f"{name} text",
            price="1000",
            duration=60,
            **extra,
        )

    def ids(self, response):
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [row["service_id"] for row in response.data["results"]]

    def test_pending_tab(self):
        response = self.client.get(LIST_URL, {"status": "pending"})
        self.assertEqual(self.ids(response), [self.pending.pk])

    def test_approved_tab(self):
        response = self.client.get(LIST_URL, {"status": "approved"})
        self.assertEqual(self.ids(response), [self.approved.pk])

    def test_rejected_tab_keeps_the_reason(self):
        response = self.client.get(LIST_URL, {"status": "rejected"})
        self.assertEqual(self.ids(response), [self.rejected.pk])
        row = response.data["results"][0]
        self.assertEqual(row["rejection_reason"], "The photos are blurry.")
        self.assertFalse(row["approved"])
        self.assertIsNotNone(row["reviewed_at"])

    def test_tabs_do_not_overlap_and_cover_all_active_services(self):
        tabs = {}
        for name in ("pending", "approved", "rejected"):
            tabs[name] = set(self.ids(self.client.get(LIST_URL, {"status": name})))
        self.assertFalse(tabs["pending"] & tabs["approved"])
        self.assertFalse(tabs["pending"] & tabs["rejected"])
        self.assertFalse(tabs["approved"] & tabs["rejected"])
        everything = set(self.ids(self.client.get(LIST_URL)))
        self.assertEqual(tabs["pending"] | tabs["approved"] | tabs["rejected"], everything)

    def test_no_status_returns_all_active_services_newest_first(self):
        response = self.client.get(LIST_URL)
        self.assertEqual(
            self.ids(response),
            [self.rejected.pk, self.approved.pk, self.pending.pk],
        )

    def test_removed_service_is_not_listed(self):
        for params in ({}, {"status": "pending"}):
            with self.subTest(params=params):
                response = self.client.get(LIST_URL, params)
                self.assertNotIn(self.removed.pk, self.ids(response))

    def test_pending_tab_matches_the_pending_endpoint(self):
        tab = set(self.ids(self.client.get(LIST_URL, {"status": "pending"})))
        pending = set(self.ids(self.client.get(PENDING_URL)))
        self.assertEqual(tab, pending)

    def test_invalid_status_is_rejected(self):
        response = self.client.get(LIST_URL, {"status": "banana"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data)

    def test_rows_have_the_pending_endpoint_fields(self):
        response = self.client.get(LIST_URL)
        row = response.data["results"][0]
        for name in (
            "service_id",
            "business",
            "name",
            "approved",
            "rejection_reason",
            "reviewed_at",
            "created_at",
        ):
            with self.subTest(field=name):
                self.assertIn(name, row)

    def test_results_are_paginated(self):
        response = self.client.get(LIST_URL, {"page_size": 2})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertIsNotNone(response.data["next"])

    def test_only_administrators_may_list(self):
        for user in (self.vendor, self.customer):
            with self.subTest(user=user.username):
                self.client.force_authenticate(user)
                response = self.client.get(LIST_URL)
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_anonymous_user_is_unauthorised(self):
        self.client.force_authenticate(None)
        response = self.client.get(LIST_URL)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
