from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from support.models import SupportMessage, SupportRequest
from support.services import change_support_request_status, create_support_request


class SupportRequesterMessagingAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = cls.make_user("support_msg_customer", User.Role.CUSTOMER)
        cls.other_customer = cls.make_user(
            "support_msg_other_customer", User.Role.CUSTOMER
        )
        cls.vendor = cls.make_user("support_msg_vendor", User.Role.VENDOR)
        cls.other_vendor = cls.make_user(
            "support_msg_other_vendor", User.Role.VENDOR
        )
        cls.admin = cls.make_user("support_msg_admin", User.Role.ADMIN)
        cls.system_admin = cls.make_user(
            "support_msg_system_admin", User.Role.SYSTEM_ADMIN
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

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def create_request(self, requester, category, subject="Message request"):
        return create_support_request(
            requester=requester,
            category=category,
            subject=subject,
            description="Please help me with this request.",
        )

    def messages_url(self, support_request):
        return reverse(
            "support-request-messages",
            kwargs={"request_id": support_request.request_id},
        )

    def test_customer_can_list_and_create_own_messages(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        first_message = SupportMessage.objects.create(
            support_request=support_request,
            sender=self.customer,
            body="Initial details.",
        )
        self.authenticate(self.customer)

        list_response = self.client.get(self.messages_url(support_request))
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(
            list_response.data["results"][0]["message_id"],
            str(first_message.message_id),
        )

        create_response = self.client.post(
            self.messages_url(support_request),
            {"body": "  Here is another detail.  "},
            format="json",
        )
        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        created_message = SupportMessage.objects.get(body="Here is another detail.")
        self.assertEqual(created_message.sender, self.customer)
        self.assertEqual(create_response.data["sender_type"], User.Role.CUSTOMER)
        self.assertNotIn("sender_id", create_response.data)

    def test_vendor_can_list_and_create_own_messages(self):
        support_request = self.create_request(
            self.vendor, SupportRequest.Category.PET_LISTINGS
        )
        self.authenticate(self.vendor)

        create_response = self.client.post(
            self.messages_url(support_request),
            {"body": "I have added the requested details."},
            format="json",
        )
        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_response.data["sender_type"], User.Role.VENDOR)

        list_response = self.client.get(self.messages_url(support_request))
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(
            list_response.data["results"][0]["body"],
            "I have added the requested details.",
        )

    def test_anonymous_admin_and_system_admin_are_not_requesters(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )

        anonymous_response = self.client.get(self.messages_url(support_request))
        self.assertEqual(
            anonymous_response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        anonymous_post = self.client.post(
            self.messages_url(support_request),
            {"body": "Anonymous message."},
            format="json",
        )
        self.assertEqual(
            anonymous_post.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        for user in (self.admin, self.system_admin):
            with self.subTest(role=user.role):
                self.authenticate(user)
                response = self.client.get(self.messages_url(support_request))
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                post_response = self.client.post(
                    self.messages_url(support_request),
                    {"body": "Admin requester message."},
                    format="json",
                )
                self.assertEqual(
                    post_response.status_code,
                    status.HTTP_403_FORBIDDEN,
                )

    def test_inactive_customer_and_vendor_are_rejected(self):
        customer_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        vendor_request = self.create_request(
            self.vendor, SupportRequest.Category.PET_LISTINGS
        )

        for user, support_request in (
            (self.customer, customer_request),
            (self.vendor, vendor_request),
        ):
            with self.subTest(role=user.role):
                user.is_active = False
                user.status = User.AccountStatus.DEACTIVATED
                user.save(update_fields=["is_active", "status"])
                self.authenticate(user)
                response = self.client.get(self.messages_url(support_request))
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                post_response = self.client.post(
                    self.messages_url(support_request),
                    {"body": "Inactive requester message."},
                    format="json",
                )
                self.assertEqual(
                    post_response.status_code,
                    status.HTTP_403_FORBIDDEN,
                )

        self.assertEqual(SupportMessage.objects.count(), 0)

    def test_requester_cannot_access_another_users_messages(self):
        customer_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        vendor_request = self.create_request(
            self.vendor, SupportRequest.Category.PET_LISTINGS
        )

        for user, foreign_request in (
            (self.other_customer, customer_request),
            (self.vendor, customer_request),
            (self.customer, vendor_request),
            (self.other_vendor, vendor_request),
        ):
            with self.subTest(role=user.role, request_id=foreign_request.pk):
                self.authenticate(user)
                list_response = self.client.get(self.messages_url(foreign_request))
                post_response = self.client.post(
                    self.messages_url(foreign_request),
                    {"body": "This must not be stored."},
                    format="json",
                )
                self.assertEqual(
                    list_response.status_code,
                    status.HTTP_404_NOT_FOUND,
                )
                self.assertEqual(
                    post_response.status_code,
                    status.HTTP_404_NOT_FOUND,
                )

        self.assertEqual(SupportMessage.objects.count(), 0)

    def test_client_cannot_set_sender_or_admin_message_fields(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        self.authenticate(self.customer)

        for protected_field, value in (
            ("sender", self.admin.pk),
            ("sender_id", self.admin.pk),
            ("support_request", "another-request"),
            ("is_internal", True),
        ):
            with self.subTest(field=protected_field):
                response = self.client.post(
                    self.messages_url(support_request),
                    {"body": "A message", protected_field: value},
                    format="json",
                )
                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

        self.assertEqual(SupportMessage.objects.count(), 0)

    def test_requester_reply_to_resolved_request_reopens_it(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        change_support_request_status(
            request_id=support_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.RESOLVED,
        )
        self.authenticate(self.customer)

        response = self.client.post(
            self.messages_url(support_request),
            {"body": "I have another question."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        support_request.refresh_from_db()
        self.assertEqual(
            support_request.status,
            SupportRequest.Status.IN_PROGRESS,
        )
        self.assertIsNone(support_request.resolved_at)

    def test_requester_cannot_reply_to_closed_request(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        change_support_request_status(
            request_id=support_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.RESOLVED,
        )
        change_support_request_status(
            request_id=support_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.CLOSED,
        )
        self.authenticate(self.customer)

        response = self.client.post(
            self.messages_url(support_request),
            {"body": "This should not be accepted."},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(SupportMessage.objects.count(), 0)

    def test_empty_and_oversized_messages_are_rejected(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        self.authenticate(self.customer)

        for body in ("  ", "x" * 2001):
            with self.subTest(length=len(body)):
                response = self.client.post(
                    self.messages_url(support_request),
                    {"body": body},
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(SupportMessage.objects.count(), 0)

    def test_messages_are_ordered_and_paginated(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        created_messages = [
            SupportMessage.objects.create(
                support_request=support_request,
                sender=self.customer,
                body=f"Message {index}",
            )
            for index in range(22)
        ]
        expected_ids = [
            str(message.pk)
            for message in sorted(
                created_messages,
                key=lambda item: (item.created_at, item.message_id),
            )
        ]
        self.authenticate(self.customer)

        first_page = self.client.get(
            self.messages_url(support_request),
            {"page_size": 20},
        )
        self.assertEqual(first_page.status_code, status.HTTP_200_OK)
        self.assertEqual(first_page.data["count"], 22)
        self.assertEqual(
            [row["message_id"] for row in first_page.data["results"]],
            expected_ids[:20],
        )
        self.assertIsNotNone(first_page.data["next"])

        second_page = self.client.get(
            self.messages_url(support_request),
            {"page_size": 20, "page": 2},
        )
        self.assertEqual(
            [row["message_id"] for row in second_page.data["results"]],
            expected_ids[20:],
        )

    def test_message_api_does_not_allow_edit_or_delete_methods(self):
        support_request = self.create_request(
            self.customer, SupportRequest.Category.PET_ADOPTION
        )
        self.authenticate(self.customer)
        url = self.messages_url(support_request)

        self.assertEqual(
            self.client.put(url, {"body": "Edited"}, format="json").status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.assertEqual(
            self.client.patch(url, {"body": "Edited"}, format="json").status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.assertEqual(
            self.client.delete(url).status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )