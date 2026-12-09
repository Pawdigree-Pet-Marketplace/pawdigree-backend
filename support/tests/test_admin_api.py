from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from support.models import SupportMessage, SupportRequest
from support.services import change_support_request_status, create_support_request


class SupportAdminAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = cls.make_user(
            "support_admin_api_customer",
            User.Role.CUSTOMER,
            first_name="Casey",
            last_name="Customer",
        )
        cls.vendor = cls.make_user(
            "support_admin_api_vendor",
            User.Role.VENDOR,
            first_name="Victor",
            last_name="Vendor",
        )
        cls.admin = cls.make_user("support_admin_api_admin", User.Role.ADMIN)
        cls.system_admin = cls.make_user(
            "support_admin_api_system_admin", User.Role.SYSTEM_ADMIN
        )
        cls.other_admin = cls.make_user(
            "support_admin_api_other_admin", User.Role.ADMIN
        )
        cls.inactive_admin = cls.make_user(
            "support_admin_api_inactive_admin",
            User.Role.ADMIN,
            is_active=False,
            status=User.AccountStatus.DEACTIVATED,
        )
        cls.non_admin_superuser = cls.make_user(
            "support_admin_api_superuser",
            User.Role.CUSTOMER,
            is_superuser=True,
            is_staff=True,
        )

    @staticmethod
    def make_user(username, role, **extra):
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="TestPassword123!",
            role=role,
            **extra,
        )

    def setUp(self):
        self.client = APIClient()
        self.customer_request = self.create_request(
            self.customer,
            SupportRequest.Category.PET_ADOPTION,
            "Adoption question",
            "Question about adopting a pet.",
        )
        self.vendor_request = self.create_request(
            self.vendor,
            SupportRequest.Category.PET_LISTINGS,
            "Listing problem",
            "Question about a listing.",
        )

    def create_request(self, requester, category, subject, description):
        return create_support_request(
            requester=requester,
            category=category,
            subject=subject,
            description=description,
        )

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def list_url(self):
        return reverse("support-admin-request-list")

    def detail_url(self, support_request):
        return reverse(
            "support-admin-request-detail",
            kwargs={"request_id": support_request.request_id},
        )

    def assignment_url(self, support_request):
        return reverse(
            "support-admin-request-assignment",
            kwargs={"request_id": support_request.request_id},
        )

    def status_url(self, support_request):
        return reverse(
            "support-admin-request-status",
            kwargs={"request_id": support_request.request_id},
        )

    def messages_url(self, support_request):
        return reverse(
            "support-admin-request-messages",
            kwargs={"request_id": support_request.request_id},
        )

    def test_active_admin_and_system_admin_can_access_unified_queue(self):
        for administrator in (self.admin, self.system_admin):
            with self.subTest(role=administrator.role):
                self.authenticate(administrator)
                response = self.client.get(self.list_url())
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data["count"], 2)
                self.assertCountEqual(
                    [row["requester_type"] for row in response.data["results"]],
                    ["CUSTOMER", "VENDOR"],
                )

    def test_anonymous_requester_and_inactive_admin_are_rejected(self):
        anonymous = self.client.get(self.list_url())
        self.assertEqual(anonymous.status_code, status.HTTP_401_UNAUTHORIZED)

        for user in (
            self.customer,
            self.vendor,
            self.inactive_admin,
            self.non_admin_superuser,
        ):
            with self.subTest(user=user.username):
                self.authenticate(user)
                response = self.client.get(self.list_url())
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_unified_queue_filters_requester_type_status_category_and_assignee(self):
        self.authenticate(self.admin)

        self.vendor_request.assigned_to = self.system_admin
        self.vendor_request.save(update_fields=["assigned_to", "updated_at"])

        filters = (
            ({"requester_type": "CUSTOMER"}, [self.customer_request]),
            ({"requester_type": "VENDOR"}, [self.vendor_request]),
            ({"status": "OPEN"}, [self.customer_request, self.vendor_request]),
            ({"category": "PET_ADOPTION"}, [self.customer_request]),
            ({"assigned_to": str(self.system_admin.pk)}, [self.vendor_request]),
            ({"assigned_to": "unassigned"}, [self.customer_request]),
        )
        for query, expected_requests in filters:
            with self.subTest(query=query):
                response = self.client.get(self.list_url(), query)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(
                    {row["request_id"] for row in response.data["results"]},
                    {str(request.request_id) for request in expected_requests},
                )

    def test_unified_queue_searches_ticket_subject_requester_name_and_email(self):
        self.authenticate(self.admin)

        search_values = (
            (self.customer_request.ticket_reference.lower(), self.customer_request),
            ("listing problem", self.vendor_request),
            ("Victor", self.vendor_request),
            ("support_admin_api_vendor@example.com", self.vendor_request),
        )
        for search, expected_request in search_values:
            with self.subTest(search=search):
                response = self.client.get(self.list_url(), {"search": search})
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data["count"], 1)
                self.assertEqual(
                    response.data["results"][0]["request_id"],
                    str(expected_request.request_id),
                )

    def test_unified_queue_rejects_invalid_filters_and_supports_pagination(self):
        self.authenticate(self.admin)

        for query in (
            {"requester_type": "ADMIN"},
            {"status": "UNKNOWN"},
            {"category": "UNKNOWN"},
            {"assigned_to": "not-an-id"},
        ):
            with self.subTest(query=query):
                response = self.client.get(self.list_url(), query)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        page = self.client.get(self.list_url(), {"page_size": 1})
        self.assertEqual(page.status_code, status.HTTP_200_OK)
        self.assertEqual(page.data["count"], 2)
        self.assertEqual(len(page.data["results"]), 1)
        self.assertIsNotNone(page.data["next"])

    def test_admin_detail_contains_safe_requester_and_assignment_fields(self):
        self.vendor_request.assigned_to = self.admin
        self.vendor_request.save(update_fields=["assigned_to", "updated_at"])
        self.authenticate(self.system_admin)

        response = self.client.get(self.detail_url(self.vendor_request))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["ticket_reference"], self.vendor_request.ticket_reference)
        self.assertEqual(response.data["requester_type"], "VENDOR")
        self.assertEqual(response.data["requester"]["id"], self.vendor.pk)
        self.assertEqual(response.data["requester"]["email"], self.vendor.email)
        self.assertEqual(response.data["assigned_to"]["id"], self.admin.pk)
        self.assertEqual(response.data["subject"], self.vendor_request.subject)
        self.assertNotIn("password", response.data["requester"])
        self.assertNotIn("is_superuser", response.data["requester"])

    def test_admin_can_assign_self_and_unassign_request(self):
        self.authenticate(self.admin)

        assign_response = self.client.patch(
            self.assignment_url(self.customer_request),
            {"assigned_to": self.admin.pk},
            format="json",
        )
        self.assertEqual(assign_response.status_code, status.HTTP_200_OK)
        self.customer_request.refresh_from_db()
        self.assertEqual(self.customer_request.assigned_to, self.admin)

        unassign_response = self.client.patch(
            self.assignment_url(self.customer_request),
            {"assigned_to": None},
            format="json",
        )
        self.assertEqual(unassign_response.status_code, status.HTTP_200_OK)
        self.customer_request.refresh_from_db()
        self.assertIsNone(self.customer_request.assigned_to)

    def test_assignment_accepts_active_admin_roles_and_rejects_others(self):
        self.authenticate(self.admin)

        for assignee in (self.admin, self.system_admin):
            with self.subTest(assignee=assignee.role):
                response = self.client.patch(
                    self.assignment_url(self.customer_request),
                    {"assigned_to": assignee.pk},
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_200_OK)

        for assignee in (
            self.customer,
            self.vendor,
            self.inactive_admin,
            self.non_admin_superuser,
        ):
            with self.subTest(invalid_assignee=assignee.username):
                response = self.client.patch(
                    self.assignment_url(self.customer_request),
                    {"assigned_to": assignee.pk},
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_assignment_rejects_unknown_fields_and_requesters(self):
        self.authenticate(self.admin)

        extra_field_response = self.client.patch(
            self.assignment_url(self.customer_request),
            {"assigned_to": self.admin.pk, "status": "CLOSED"},
            format="json",
        )
        self.assertEqual(
            extra_field_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.authenticate(self.customer)
        forbidden_response = self.client.patch(
            self.assignment_url(self.customer_request),
            {"assigned_to": self.admin.pk},
            format="json",
        )
        self.assertEqual(
            forbidden_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_status_endpoint_enforces_lifecycle_and_admin_closure(self):
        self.authenticate(self.admin)

        invalid_skip = self.client.patch(
            self.status_url(self.customer_request),
            {"status": SupportRequest.Status.CLOSED},
            format="json",
        )
        self.assertEqual(invalid_skip.status_code, status.HTTP_400_BAD_REQUEST)

        in_progress = self.client.patch(
            self.status_url(self.customer_request),
            {"status": SupportRequest.Status.IN_PROGRESS},
            format="json",
        )
        self.assertEqual(in_progress.status_code, status.HTTP_200_OK)

        resolved = self.client.patch(
            self.status_url(self.customer_request),
            {"status": SupportRequest.Status.RESOLVED},
            format="json",
        )
        self.assertEqual(resolved.status_code, status.HTTP_200_OK)
        self.customer_request.refresh_from_db()
        self.assertIsNotNone(self.customer_request.resolved_at)

        closed = self.client.patch(
            self.status_url(self.customer_request),
            {"status": SupportRequest.Status.CLOSED},
            format="json",
        )
        self.assertEqual(closed.status_code, status.HTTP_200_OK)
        self.customer_request.refresh_from_db()
        self.assertIsNotNone(self.customer_request.closed_at)

    def test_status_endpoint_rejects_invalid_status_and_requester(self):
        self.authenticate(self.admin)
        invalid_response = self.client.patch(
            self.status_url(self.customer_request),
            {"status": "NOT_A_STATUS"},
            format="json",
        )
        self.assertEqual(invalid_response.status_code, status.HTTP_400_BAD_REQUEST)

        self.authenticate(self.vendor)
        forbidden_response = self.client.patch(
            self.status_url(self.customer_request),
            {"status": SupportRequest.Status.IN_PROGRESS},
            format="json",
        )
        self.assertEqual(forbidden_response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_list_and_create_messages_for_any_request(self):
        self.authenticate(self.system_admin)

        for support_request in (self.customer_request, self.vendor_request):
            with self.subTest(requester_type=support_request.requester_type):
                create_response = self.client.post(
                    self.messages_url(support_request),
                    {"body": "We are reviewing your request."},
                    format="json",
                )
                self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
                self.assertEqual(create_response.data["sender_type"], "SUPPORT")
                list_response = self.client.get(self.messages_url(support_request))
                self.assertEqual(list_response.status_code, status.HTTP_200_OK)
                self.assertEqual(list_response.data["count"], 1)

        self.customer_request.refresh_from_db()
        self.vendor_request.refresh_from_db()
        self.assertEqual(
            self.customer_request.status,
            SupportRequest.Status.IN_PROGRESS,
        )
        self.assertEqual(
            self.vendor_request.status,
            SupportRequest.Status.IN_PROGRESS,
        )

    def test_admin_reply_to_resolved_reopens_request_and_closed_reply_is_rejected(self):
        change_support_request_status(
            request_id=self.customer_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.RESOLVED,
        )
        self.authenticate(self.admin)

        reopened = self.client.post(
            self.messages_url(self.customer_request),
            {"body": "Following up with more information."},
            format="json",
        )
        self.assertEqual(reopened.status_code, status.HTTP_201_CREATED)
        self.customer_request.refresh_from_db()
        self.assertEqual(
            self.customer_request.status,
            SupportRequest.Status.IN_PROGRESS,
        )

        change_support_request_status(
            request_id=self.vendor_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.RESOLVED,
        )
        change_support_request_status(
            request_id=self.vendor_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.CLOSED,
        )
        closed_response = self.client.post(
            self.messages_url(self.vendor_request),
            {"body": "Reply to closed request."},
            format="json",
        )
        self.assertEqual(closed_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_messages_are_append_only(self):
        self.authenticate(self.admin)
        url = self.messages_url(self.customer_request)
        response = self.client.post(url, {"body": "Admin response."}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        for method in ("put", "patch", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(
                    url,
                    {"body": "Changed response."} if method != "delete" else None,
                    **({"format": "json"} if method != "delete" else {}),
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_405_METHOD_NOT_ALLOWED,
                )

    def test_inactive_admin_and_non_admin_superuser_are_forbidden(self):
        self.customer_request.assigned_to = self.admin
        self.customer_request.save(update_fields=["assigned_to", "updated_at"])

        for user in (self.inactive_admin, self.non_admin_superuser):
            with self.subTest(user=user.username):
                self.authenticate(user)
                list_response = self.client.get(self.list_url())
                self.assertEqual(list_response.status_code, status.HTTP_403_FORBIDDEN)
                detail_response = self.client.get(
                    self.detail_url(self.customer_request)
                )
                self.assertEqual(
                    detail_response.status_code,
                    status.HTTP_403_FORBIDDEN,
                )