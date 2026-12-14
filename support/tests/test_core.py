from unittest.mock import patch

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts.models import User
from support.models import SupportMessage, SupportRequest
from support.services import (
    add_support_message,
    assign_support_request,
    change_support_request_status,
    create_support_request,
)
from support.models import support_attachment_upload_path


class SupportModelTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username="support_model_customer",
            email="support-model-customer@example.com",
            password="TestPassword123!",
            role=User.Role.CUSTOMER,
        )
        self.vendor = User.objects.create_user(
            username="support_model_vendor",
            email="support-model-vendor@example.com",
            password="TestPassword123!",
            role=User.Role.VENDOR,
        )

    def make_request(self, requester, requester_type, category, ticket_reference):
        return SupportRequest(
            ticket_reference=ticket_reference,
            requester=requester,
            requester_type=requester_type,
            category=category,
            subject="Account question",
            description="Please help with my account.",
        )

    def test_requester_type_and_category_must_match_during_model_validation(self):
        support_request = self.make_request(
            self.customer,
            SupportRequest.RequesterType.CUSTOMER,
            SupportRequest.Category.ACCOUNT_VERIFICATION,
            "SUP-MODEL1",
        )

        with self.assertRaises(DjangoValidationError):
            support_request.full_clean()

    def test_requester_type_and_category_are_enforced_by_database(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SupportRequest.objects.create(
                    ticket_reference="SUP-DBCHK1",
                    requester=self.customer,
                    requester_type=SupportRequest.RequesterType.CUSTOMER,
                    category=SupportRequest.Category.PET_LISTINGS,
                    subject="Invalid category pair",
                    description="This category belongs to vendors.",
                )

        self.assertFalse(
            SupportRequest.objects.filter(ticket_reference="SUP-DBCHK1").exists()
        )

    def test_requester_type_is_immutable_after_creation(self):
        support_request = create_support_request(
            requester=self.customer,
            category=SupportRequest.Category.ACCOUNT_PROFILE,
            subject="Immutable requester snapshot",
            description="The stored requester type is a snapshot.",
        )
        support_request.requester_type = SupportRequest.RequesterType.VENDOR

        with self.assertRaises(DjangoValidationError):
            support_request.save()
        with self.assertRaises(DjangoValidationError):
            SupportRequest.objects.filter(pk=support_request.pk).update(
                requester_type=SupportRequest.RequesterType.VENDOR
            )
        with self.assertRaises(DjangoValidationError):
            SupportRequest.objects.bulk_update(
                [support_request], ["requester_type"]
            )

        support_request.refresh_from_db()
        self.assertEqual(
            support_request.requester_type,
            SupportRequest.RequesterType.CUSTOMER,
        )

    def test_requester_type_snapshot_survives_later_user_role_change(self):
        support_request = create_support_request(
            requester=self.customer,
            category=SupportRequest.Category.ACCOUNT_PROFILE,
            subject="Historical requester role",
            description="This ticket retains its original requester type.",
        )
        self.customer.role = User.Role.VENDOR
        self.customer.save(update_fields=["role"])

        support_request.refresh_from_db()
        support_request.full_clean()

        self.assertEqual(
            support_request.requester_type,
            SupportRequest.RequesterType.CUSTOMER,
        )

    def test_ticket_reference_is_unique(self):
        support_request = create_support_request(
            requester=self.customer,
            category=SupportRequest.Category.ACCOUNT_PROFILE,
            subject="First request",
            description="I need help with my profile.",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SupportRequest.objects.create(
                    ticket_reference=support_request.ticket_reference,
                    requester=self.customer,
                    requester_type=SupportRequest.RequesterType.CUSTOMER,
                    category=SupportRequest.Category.ACCOUNT_PROFILE,
                    subject="Duplicate reference",
                    description="This reference is already used.",
                )

    def test_attachment_upload_path_uses_random_name_and_keeps_extension(self):
        first_path = support_attachment_upload_path(
            None, "customer-private-document.PDF"
        )
        second_path = support_attachment_upload_path(
            None, "customer-private-document.PDF"
        )

        self.assertRegex(first_path, r"^support_attachments/[0-9a-f]{32}\.pdf$")
        self.assertNotEqual(first_path, second_path)
        self.assertNotIn("customer-private-document", first_path)


class SupportServiceTests(TestCase):
    def setUp(self):
        self.customer = self.make_user("support_customer", User.Role.CUSTOMER)
        self.vendor = self.make_user("support_vendor", User.Role.VENDOR)
        self.admin = self.make_user("support_admin", User.Role.ADMIN)
        self.system_admin = self.make_user(
            "support_system_admin", User.Role.SYSTEM_ADMIN
        )

    def make_user(self, username, role, **extra):
        return User.objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="TestPassword123!",
            role=role,
            **extra,
        )

    def make_request(self, **overrides):
        values = {
            "requester": self.customer,
            "category": SupportRequest.Category.PET_ADOPTION,
            "subject": "Question about an adoption",
            "description": "I would like to know more about the process.",
        }
        values.update(overrides)
        return create_support_request(**values)

    def test_customer_request_derives_type_and_starts_open(self):
        support_request = self.make_request()

        self.assertEqual(
            support_request.requester_type,
            SupportRequest.RequesterType.CUSTOMER,
        )
        self.assertEqual(support_request.status, SupportRequest.Status.OPEN)
        self.assertRegex(support_request.ticket_reference, r"^SUP-[A-Z0-9]{6}$")
        self.assertEqual(support_request.requester, self.customer)

    def test_vendor_request_derives_type_and_accepts_vendor_category(self):
        support_request = self.make_request(
            requester=self.vendor,
            category=SupportRequest.Category.PET_LISTINGS,
        )

        self.assertEqual(
            support_request.requester_type,
            SupportRequest.RequesterType.VENDOR,
        )
        self.assertEqual(support_request.status, SupportRequest.Status.OPEN)

    def test_each_request_gets_a_distinct_non_sequential_reference(self):
        first = self.make_request()
        second = self.make_request(subject="A second question")

        self.assertNotEqual(first.ticket_reference, second.ticket_reference)
        self.assertTrue(
            SupportRequest.objects.filter(
                ticket_reference=first.ticket_reference
            ).exists()
        )

    def test_ticket_reference_collision_retries_with_a_new_reference(self):
        existing_request = self.make_request()

        with patch(
            "support.services._new_ticket_reference",
            side_effect=[existing_request.ticket_reference, "SUP-RETRY1"],
        ):
            retried_request = self.make_request(subject="Retry reference")

        self.assertEqual(retried_request.ticket_reference, "SUP-RETRY1")
        self.assertNotEqual(
            retried_request.ticket_reference,
            existing_request.ticket_reference,
        )

    def test_requester_cannot_submit_another_role_category(self):
        with self.assertRaises(ValidationError):
            self.make_request(category=SupportRequest.Category.ACCOUNT_VERIFICATION)

    def test_admin_cannot_create_a_request(self):
        with self.assertRaises(PermissionDenied):
            self.make_request(
                requester=self.admin,
                category=SupportRequest.Category.ACCOUNT_PROFILE,
            )

    def test_subject_and_description_are_required(self):
        with self.assertRaises(ValidationError):
            self.make_request(subject="   ")
        with self.assertRaises(ValidationError):
            self.make_request(description="  ")

    def test_active_admin_and_system_admin_can_be_assigned(self):
        support_request = self.make_request()

        assigned = assign_support_request(
            request_id=support_request.pk,
            actor=self.admin,
            assigned_to=self.system_admin,
        )

        self.assertEqual(assigned.assigned_to, self.system_admin)

    def test_only_active_admin_roles_can_be_assigned(self):
        support_request = self.make_request()
        inactive_admin = self.make_user(
            "inactive_support_admin",
            User.Role.ADMIN,
            is_active=False,
            status=User.AccountStatus.DEACTIVATED,
        )

        for assignee in (self.customer, self.vendor, inactive_admin):
            with self.subTest(assignee=assignee.username):
                with self.assertRaises(ValidationError):
                    assign_support_request(
                        request_id=support_request.pk,
                        actor=self.admin,
                        assigned_to=assignee,
                    )

    def test_only_active_admins_can_assign_requests(self):
        support_request = self.make_request()

        with self.assertRaises(PermissionDenied):
            assign_support_request(
                request_id=support_request.pk,
                actor=self.vendor,
                assigned_to=self.admin,
            )

    def test_admin_status_lifecycle_and_timestamps(self):
        support_request = self.make_request()

        in_progress = change_support_request_status(
            request_id=support_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.IN_PROGRESS,
        )
        self.assertEqual(in_progress.status, SupportRequest.Status.IN_PROGRESS)
        self.assertIsNone(in_progress.resolved_at)

        resolved = change_support_request_status(
            request_id=support_request.pk,
            actor=self.system_admin,
            new_status=SupportRequest.Status.RESOLVED,
        )
        self.assertEqual(resolved.status, SupportRequest.Status.RESOLVED)
        self.assertIsNotNone(resolved.resolved_at)
        self.assertIsNone(resolved.closed_at)

        closed = change_support_request_status(
            request_id=support_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.CLOSED,
        )
        self.assertEqual(closed.status, SupportRequest.Status.CLOSED)
        self.assertIsNotNone(closed.resolved_at)
        self.assertIsNotNone(closed.closed_at)

    def test_admin_cannot_skip_status_lifecycle(self):
        support_request = self.make_request()

        with self.assertRaises(ValidationError):
            change_support_request_status(
                request_id=support_request.pk,
                actor=self.admin,
                new_status=SupportRequest.Status.CLOSED,
            )

        support_request.refresh_from_db()
        self.assertEqual(support_request.status, SupportRequest.Status.OPEN)

    def test_requester_cannot_change_status(self):
        support_request = self.make_request()

        with self.assertRaises(PermissionDenied):
            change_support_request_status(
                request_id=support_request.pk,
                actor=self.customer,
                new_status=SupportRequest.Status.RESOLVED,
            )

    def test_requester_reply_reopens_resolved_request(self):
        support_request = self.make_request()
        change_support_request_status(
            request_id=support_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.RESOLVED,
        )

        message = add_support_message(
            request_id=support_request.pk,
            sender=self.customer,
            body="I have another question.",
        )

        support_request.refresh_from_db()
        self.assertEqual(message.sender, self.customer)
        self.assertEqual(message.body, "I have another question.")
        self.assertEqual(support_request.status, SupportRequest.Status.IN_PROGRESS)
        self.assertIsNone(support_request.resolved_at)

    def test_admin_reply_moves_open_or_resolved_request_to_in_progress(self):
        open_request = self.make_request()
        add_support_message(
            request_id=open_request.pk,
            sender=self.admin,
            body="We are looking into this.",
        )
        open_request.refresh_from_db()
        self.assertEqual(open_request.status, SupportRequest.Status.IN_PROGRESS)

        resolved_request = self.make_request(subject="Resolved request follow-up")
        change_support_request_status(
            request_id=resolved_request.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.RESOLVED,
        )
        add_support_message(
            request_id=resolved_request.pk,
            sender=self.system_admin,
            body="Additional information is available.",
        )
        resolved_request.refresh_from_db()
        self.assertEqual(
            resolved_request.status,
            SupportRequest.Status.IN_PROGRESS,
        )
        self.assertIsNone(resolved_request.resolved_at)

    def test_closed_requests_reject_requester_and_admin_replies(self):
        support_request = self.make_request()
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

        for sender in (self.customer, self.admin):
            with self.subTest(sender=sender.username):
                with self.assertRaises(ValidationError):
                    add_support_message(
                        request_id=support_request.pk,
                        sender=sender,
                        body="This reply must be rejected.",
                    )

    def test_nonparticipant_cannot_reply(self):
        support_request = self.make_request()
        other_customer = self.make_user(
            "other_support_customer", User.Role.CUSTOMER
        )

        with self.assertRaises(PermissionDenied):
            add_support_message(
                request_id=support_request.pk,
                sender=other_customer,
                body="I am not the requester.",
            )

    def test_message_body_is_required_and_limited(self):
        support_request = self.make_request()

        with self.assertRaises(ValidationError):
            add_support_message(
                request_id=support_request.pk,
                sender=self.customer,
                body="  ",
            )
        with self.assertRaises(ValidationError):
            add_support_message(
                request_id=support_request.pk,
                sender=self.customer,
                body="x" * 2001,
            )

    def test_support_messages_are_append_only(self):
        support_request = self.make_request()
        message = add_support_message(
            request_id=support_request.pk,
            sender=self.customer,
            body="Original message.",
        )
        message.body = "Edited message."

        with self.assertRaises(DjangoValidationError):
            message.save()
        with self.assertRaises(DjangoValidationError):
            message.delete()
        with self.assertRaises(DjangoValidationError):
            SupportMessage.objects.filter(pk=message.pk).update(
                body="Bulk edited message."
            )
        with self.assertRaises(DjangoValidationError):
            SupportMessage.objects.filter(pk=message.pk).delete()

        message.refresh_from_db()
        self.assertEqual(message.body, "Original message.")
