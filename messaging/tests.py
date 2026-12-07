from unittest import mock

from django.db import IntegrityError, connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from businesses.models import Business
from notification.models import Notification

from .models import Conversation, Message
from .services import create_or_get_conversation


class MessagingTestCase(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="messagecustomer", email="message.customer@example.com",
            password="Password1!x", role=User.Role.CUSTOMER,
            first_name="Mina",
        )
        self.other_customer = User.objects.create_user(
            username="othermessagecustomer", email="other.message@example.com",
            password="Password1!x", role=User.Role.CUSTOMER,
        )
        self.vendor = User.objects.create_user(
            username="messagevendor", email="message.vendor@example.com",
            password="Password1!x", role=User.Role.VENDOR,
            first_name="Victor",
        )
        self.other_vendor = User.objects.create_user(
            username="othermessagevendor", email="other.message.vendor@example.com",
            password="Password1!x", role=User.Role.VENDOR,
        )
        self.business = Business.objects.create(
            vendor=self.vendor,
            name="Message Pet Shop",
            description="General messaging test business",
            contact="0700000000",
            email="shop@example.com",
            address="1 Test Street",
            city_district="Kampala",
            verification_status=Business.VerificationStatus.APPROVED,
            is_active=True,
        )
        self.other_business = Business.objects.create(
            vendor=self.other_vendor,
            name="Other Message Shop",
            description="Other vendor business",
            contact="0700000001",
            email="other-shop@example.com",
            address="2 Test Street",
            city_district="Entebbe",
            verification_status=Business.VerificationStatus.APPROVED,
            is_active=True,
        )
        self.client = APIClient()

    def customer_post(self, path, data):
        self.client.force_authenticate(self.customer)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(path, data, format="json")

    def create_conversation(self):
        return self.customer_post("/api/conversations/", {
            "business": str(self.business.pk),
            "subject": "Product question",
            "message": "Is this product available?",
        })


class ConversationTests(MessagingTestCase):
    def test_customer_creates_conversation_and_message(self):
        response = self.create_conversation()
        self.assertEqual(response.status_code, 201)
        data = response.json()
        conversation = Conversation.objects.get(pk=data["conversation"]["conversation_id"])
        message = Message.objects.get(pk=data["message"]["message_id"])
        self.assertEqual(conversation.customer, self.customer)
        self.assertEqual(conversation.vendor, self.vendor)
        self.assertEqual(conversation.business, self.business)
        self.assertEqual(message.sender, self.customer)
        self.assertEqual(message.recipient, self.vendor)
        self.assertFalse(message.is_read)

        self.assertEqual(
            Notification.objects.filter(
                user=self.vendor,
                type=Notification.Type.CONVERSATION_NEW,
            ).count(),
            1,
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.vendor,
                type=Notification.Type.CONVERSATION_MESSAGE,
            ).count(),
            1,
        )

    def test_email_shaped_customer_username_is_hidden_from_vendor_and_notifications(self):
        private_email = "private.customer@example.com"
        self.customer.username = private_email
        self.customer.first_name = ""
        self.customer.last_name = ""
        self.customer.save(update_fields=["username", "first_name", "last_name"])

        response = self.create_conversation()
        self.assertEqual(response.status_code, 201)

        self.client.force_authenticate(self.vendor)
        vendor_list = self.client.get("/api/vendor/conversations/")
        self.assertEqual(vendor_list.status_code, 200)
        conversation = vendor_list.json()["results"][0]
        self.assertEqual(conversation["customer_name"], "Customer")
        self.assertNotIn(private_email, vendor_list.content.decode())

        notification_text = " ".join(
            Notification.objects.filter(user=self.vendor).values_list("message", flat=True)
        )
        self.assertNotIn(private_email, notification_text)
        self.assertIn("Customer", notification_text)

    def test_duplicate_conversation_reuses_thread_and_saves_message(self):
        first = self.create_conversation()
        conversation_id = first.json()["conversation"]["conversation_id"]

        second = self.customer_post("/api/conversations/", {
            "business": str(self.business.pk),
            "subject": "Ignored duplicate subject",
            "message": "Please tell me more.",
        })

        self.assertEqual(second.status_code, 201)
        self.assertFalse(second.json()["created"])
        self.assertEqual(second.json()["conversation"]["conversation_id"], conversation_id)
        conversation = Conversation.objects.get(pk=conversation_id)
        self.assertEqual(conversation.messages.count(), 2)
        self.assertTrue(conversation.messages.filter(body="Please tell me more.").exists())

    def test_conversation_create_recovers_from_simulated_unique_conflict(self):
        """Simulate the uniqueness error; this is not a concurrent-thread test."""
        existing = self.create_conversation().json()["conversation"]
        conversation = Conversation.objects.get(pk=existing["conversation_id"])
        real_select_for_update = Conversation.objects.select_for_update
        initial_queryset = mock.Mock()
        initial_queryset.filter.return_value.first.return_value = None

        with (
            mock.patch.object(
                Conversation.objects,
                "select_for_update",
                side_effect=[initial_queryset, real_select_for_update()],
            ),
            mock.patch.object(
                Conversation.objects,
                "create",
                side_effect=IntegrityError("simulated unique constraint race"),
            ),
        ):
            recovered, message, created = create_or_get_conversation(
                self.customer,
                self.business,
                "A later subject",
                "This message must be saved after recovery.",
            )

        self.assertFalse(created)
        self.assertEqual(recovered.pk, conversation.pk)
        self.assertEqual(message.conversation_id, conversation.pk)
        self.assertTrue(
            conversation.messages.filter(
                body="This message must be saved after recovery."
            ).exists()
        )

    def test_missing_or_foreign_business_is_not_created(self):
        self.client.force_authenticate(self.customer)
        missing = self.client.post("/api/conversations/", {
            "business": "00000000-0000-0000-0000-000000000000",
            "message": "Hello",
        }, format="json")
        self.assertEqual(missing.status_code, 404)
        foreign = self.customer_post("/api/conversations/", {
            "business": str(self.other_business.pk),
            "message": "Hello",
        })
        self.assertEqual(foreign.status_code, 201)

    def test_customer_list_is_scoped(self):
        self.create_conversation()
        self.client.force_authenticate(self.other_customer)
        response = self.client.get("/api/conversations/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 0)

    def test_vendor_list_is_scoped_and_business_filter_is_validated(self):
        self.create_conversation()
        self.client.force_authenticate(self.vendor)
        own = self.client.get("/api/vendor/conversations/")
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.json()["count"], 1)

        filtered = self.client.get("/api/vendor/conversations/", {
            "business": str(self.business.pk),
        })
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(filtered.json()["count"], 1)

        foreign = self.client.get("/api/vendor/conversations/", {
            "business": str(self.other_business.pk),
        })
        malformed = self.client.get("/api/vendor/conversations/", {"business": "bad"})
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(malformed.status_code, 400)

    def test_customer_and_vendor_replies_derive_participants(self):
        conversation_response = self.create_conversation()
        conversation_id = conversation_response.json()["conversation"]["conversation_id"]
        url = f"/api/conversations/{conversation_id}/messages/"

        self.client.force_authenticate(self.vendor)
        with self.captureOnCommitCallbacks(execute=True):
            vendor_reply = self.client.post(url, {"body": "It is available."}, format="json")
        self.assertEqual(vendor_reply.status_code, 201)
        vendor_message = Message.objects.get(pk=vendor_reply.json()["message_id"])
        self.assertEqual(vendor_message.sender, self.vendor)
        self.assertEqual(vendor_message.recipient, self.customer)

        self.client.force_authenticate(self.customer)
        with self.captureOnCommitCallbacks(execute=True):
            customer_reply = self.client.post(url, {
                "body": "Thank you.",
                "recipient_id": self.other_vendor.pk,
            }, format="json")
        self.assertEqual(customer_reply.status_code, 400)

    def test_client_cannot_choose_sender_or_recipient(self):
        conversation_response = self.create_conversation()
        conversation_id = conversation_response.json()["conversation"]["conversation_id"]
        url = f"/api/conversations/{conversation_id}/messages/"

        self.client.force_authenticate(self.customer)
        for bad in ({"sender": self.other_vendor.pk}, {"recipient": self.other_vendor.pk}):
            with self.subTest(bad=bad):
                response = self.client.post(url, {"body": "Hello", **bad}, format="json")
                self.assertEqual(response.status_code, 400)

    def test_foreign_conversation_access_is_denied(self):
        conversation_response = self.create_conversation()
        conversation_id = conversation_response.json()["conversation"]["conversation_id"]
        url = f"/api/conversations/{conversation_id}/messages/"
        read_url = f"/api/conversations/{conversation_id}/read/"

        self.client.force_authenticate(self.other_customer)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"body": "Hello"}, format="json").status_code, 404)

        self.client.force_authenticate(self.other_vendor)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.post(url, {"body": "Unauthorized reply."}, format="json").status_code,
            404,
        )
        self.assertEqual(self.client.post(read_url).status_code, 404)
        message = Message.objects.get(conversation_id=conversation_id)
        self.assertFalse(message.is_read)

    def test_notification_callback_failure_does_not_fail_message_creation(self):
        with mock.patch(
            "messaging.services.notify_conversation_message",
            side_effect=RuntimeError("simulated notification failure"),
        ):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.create_conversation()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Message.objects.count(), 1)

    def test_invalid_message_body_is_rejected(self):
        conversation_response = self.create_conversation()
        conversation_id = conversation_response.json()["conversation"]["conversation_id"]
        url = f"/api/conversations/{conversation_id}/messages/"
        self.client.force_authenticate(self.customer)

        for body in ("", "   ", "x" * 2001):
            with self.subTest(body=body[:20]):
                response = self.client.post(url, {"body": body}, format="json")
                self.assertEqual(response.status_code, 400)

    def test_only_recipient_messages_are_marked_read_and_unread_is_accurate(self):
        conversation_response = self.create_conversation()
        conversation_id = conversation_response.json()["conversation"]["conversation_id"]

        conversation = Conversation.objects.get(pk=conversation_id)
        incoming = conversation.messages.get()

        self.client.force_authenticate(self.vendor)
        with self.captureOnCommitCallbacks(execute=True):
            reply = self.client.post(
                f"/api/conversations/{conversation_id}/messages/",
                {"body": "Here is a reply."},
                format="json",
            )
        self.assertEqual(reply.status_code, 201)

        vendor_unread = conversation.messages.filter(recipient=self.vendor, is_read=False).count()
        self.assertEqual(vendor_unread, 1)

        read = self.client.post(f"/api/conversations/{conversation_id}/read/")
        self.assertEqual(read.status_code, 200)
        self.assertEqual(read.json()["marked_read"], 1)
        self.assertEqual(read.json()["unread_count"], 0)

        incoming.refresh_from_db()
        outgoing = conversation.messages.exclude(pk=incoming.pk).get()
        outgoing.refresh_from_db()
        self.assertTrue(incoming.is_read)
        self.assertIsNotNone(incoming.read_at)
        self.assertFalse(outgoing.is_read)

    def test_notification_event_deduplication(self):
        from .notifications import notify_conversation_message

        first = self.create_conversation()
        message_id = first.json()["message"]["message_id"]

        notify_conversation_message(message_id)
        notify_conversation_message(message_id)

        message_notifications = Notification.objects.filter(
            user=self.vendor,
            type=Notification.Type.CONVERSATION_MESSAGE,
            reference_id=first.json()["conversation"]["conversation_id"],
        )
        self.assertEqual(message_notifications.count(), 1)

    def test_customer_and_vendor_conversation_lists_have_constant_query_counts(self):
        def add_conversation(business, customer):
            conversation = Conversation.objects.create(
                customer=customer,
                vendor=self.vendor,
                business=business,
                subject="Comparison question",
            )
            Message.objects.create(
                conversation=conversation,
                sender=customer,
                recipient=self.vendor,
                body=f"Message for {business.name}",
            )
            return conversation

        extra_businesses = [
            Business.objects.create(
                vendor=self.vendor,
                name=f"Additional Shop {index}",
                description="Conversation query-count test",
                contact=f"07000000{index:02d}",
                email=f"additional-shop-{index}@example.com",
                address=f"{index} Test Street",
                city_district="Kampala",
                verification_status=Business.VerificationStatus.APPROVED,
                is_active=True,
            )
            for index in range(1, 4)
        ]
        add_conversation(self.business, self.customer)

        for user, path in (
            (self.customer, "/api/conversations/"),
            (self.vendor, "/api/vendor/conversations/"),
        ):
            Conversation.objects.filter(business__in=extra_businesses).delete()
            self.client.force_authenticate(user)
            with CaptureQueriesContext(connection) as one_conversation_queries:
                one_response = self.client.get(path)
            self.assertEqual(one_response.status_code, 200)
            one_result = one_response.json()["results"][0]
            expected_unread = 1 if user == self.vendor else 0
            self.assertEqual(one_result["unread_count"], expected_unread)
            self.assertEqual(one_result["last_message_preview"], "Message for Message Pet Shop")

            for business in extra_businesses:
                add_conversation(business, self.customer)

            with CaptureQueriesContext(connection) as multiple_conversation_queries:
                multiple_response = self.client.get(path)
            self.assertEqual(multiple_response.status_code, 200)
            self.assertEqual(multiple_response.json()["count"], 4)
            self.assertEqual(
                len(multiple_conversation_queries),
                len(one_conversation_queries),
            )
