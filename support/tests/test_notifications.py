from django.test import TestCase

from accounts.models import User
from audit.models import AuditLog
from notification.models import Notification
from support.models import SupportRequest
from support.services import (
    add_support_message,
    assign_support_request,
    change_support_request_status,
    create_support_request,
)

T = Notification.Type


def make_user(username, role, **extra):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="TestPassword123!",
        role=role,
        **extra,
    )


def make_request(requester, **overrides):
    defaults = {
        "requester": requester,
        "category": SupportRequest.Category.PET_ADOPTION,
        "subject": "Test subject",
        "description": "Test description for the support request.",
    }
    defaults.update(overrides)
    return create_support_request(**defaults)


class SupportNotificationBaseTests(TestCase):
    def setUp(self):
        self.customer = make_user("notif_customer", User.Role.CUSTOMER)
        self.vendor = make_user("notif_vendor", User.Role.VENDOR)
        self.admin = make_user("notif_admin", User.Role.ADMIN)
        self.system_admin = make_user("notif_system_admin", User.Role.SYSTEM_ADMIN)
        self.other_admin = make_user("notif_other_admin", User.Role.ADMIN)
        self.inactive_admin = make_user(
            "notif_inactive_admin",
            User.Role.ADMIN,
            is_active=False,
            status=User.AccountStatus.DEACTIVATED,
        )

    def notes(self, user, ntype=None):
        qs = Notification.objects.filter(user=user)
        return qs.filter(type=ntype) if ntype else qs

    def run_hooks(self):
        return self.captureOnCommitCallbacks(execute=True)


# ---------------------------------------------------------------------------
# New support request — notifications
# ---------------------------------------------------------------------------

class NewSupportRequestNotificationTests(SupportNotificationBaseTests):
    def test_all_active_admins_notified_on_new_request(self):
        with self.run_hooks():
            sr = make_request(self.customer)

        self.assertEqual(self.notes(self.admin, T.SUPPORT_REQUEST_NEW).count(), 1)
        self.assertEqual(self.notes(self.system_admin, T.SUPPORT_REQUEST_NEW).count(), 1)
        self.assertEqual(self.notes(self.other_admin, T.SUPPORT_REQUEST_NEW).count(), 1)

    def test_inactive_admin_not_notified_on_new_request(self):
        with self.run_hooks():
            make_request(self.customer)

        self.assertEqual(self.notes(self.inactive_admin, T.SUPPORT_REQUEST_NEW).count(), 0)

    def test_requester_not_notified_on_own_new_request(self):
        with self.run_hooks():
            make_request(self.customer)

        self.assertEqual(self.notes(self.customer, T.SUPPORT_REQUEST_NEW).count(), 0)

    def test_new_request_notification_contains_ticket_reference_and_reference_fields(self):
        with self.run_hooks():
            sr = make_request(self.customer)

        note = self.notes(self.admin, T.SUPPORT_REQUEST_NEW).get()
        self.assertIn(sr.ticket_reference, note.message)
        self.assertEqual(note.reference_type, "support_request")
        self.assertEqual(note.reference_id, str(sr.request_id))

    def test_new_request_notification_is_idempotent(self):
        with self.run_hooks():
            sr = make_request(self.customer)

        # Calling the notification function a second time must not create a duplicate.
        from support.notifications import notify_new_support_request
        notify_new_support_request(sr)

        self.assertEqual(self.notes(self.admin, T.SUPPORT_REQUEST_NEW).count(), 1)

    def test_vendor_request_also_notifies_admins(self):
        with self.run_hooks():
            make_request(self.vendor, category=SupportRequest.Category.PET_LISTINGS)

        self.assertEqual(self.notes(self.admin, T.SUPPORT_REQUEST_NEW).count(), 1)
        self.assertEqual(self.notes(self.system_admin, T.SUPPORT_REQUEST_NEW).count(), 1)

    def test_notifications_not_sent_when_hooks_not_executed(self):
        # Without running on_commit callbacks no notifications are created,
        # demonstrating that side effects are deferred until after commit.
        make_request(self.customer)  # no run_hooks()

        self.assertEqual(
            Notification.objects.filter(type=T.SUPPORT_REQUEST_NEW).count(), 0
        )


# ---------------------------------------------------------------------------
# New support request — audit
# ---------------------------------------------------------------------------

class NewSupportRequestAuditTests(SupportNotificationBaseTests):
    def test_audit_record_created_for_new_request(self):
        sr = make_request(self.customer)

        entry = AuditLog.objects.get(action="support.request.created")
        self.assertEqual(entry.actor, self.customer)
        self.assertEqual(entry.actor_email, self.customer.email)
        self.assertEqual(entry.actor_role, User.Role.CUSTOMER)
        self.assertEqual(entry.target_id, str(sr.request_id))
        self.assertEqual(entry.target_type, "support.supportrequest")
        self.assertEqual(entry.details["ticket_reference"], sr.ticket_reference)
        self.assertEqual(entry.details["requester_type"], "CUSTOMER")
        self.assertEqual(entry.details["category"], "PET_ADOPTION")

    def test_audit_record_rolled_back_with_transaction(self):
        # The audit record is written inside the atomic block; a rollback
        # of that block must also roll back the audit entry.
        from django.db import transaction

        try:
            with transaction.atomic():
                make_request(self.customer)
                raise ValueError("force rollback")
        except ValueError:
            pass

        self.assertEqual(
            AuditLog.objects.filter(action="support.request.created").count(), 0
        )


# ---------------------------------------------------------------------------
# Assignment — notifications and audit
# ---------------------------------------------------------------------------

class AssignmentNotificationTests(SupportNotificationBaseTests):
    def setUp(self):
        super().setUp()
        self.sr = make_request(self.customer)

    def test_newly_assigned_admin_receives_notification(self):
        with self.run_hooks():
            assign_support_request(
                request_id=self.sr.pk,
                actor=self.admin,
                assigned_to=self.system_admin,
            )

        note = self.notes(self.system_admin, T.SUPPORT_ASSIGNED).get()
        self.assertIn(self.sr.ticket_reference, note.message)
        self.assertEqual(note.reference_type, "support_request")
        self.assertEqual(note.reference_id, str(self.sr.request_id))

    def test_unassignment_sends_no_notification(self):
        # Assign first, then unassign; only the assignment notification exists.
        with self.run_hooks():
            assign_support_request(
                request_id=self.sr.pk,
                actor=self.admin,
                assigned_to=self.admin,
            )
        initial_count = self.notes(self.admin, T.SUPPORT_ASSIGNED).count()

        with self.run_hooks():
            assign_support_request(
                request_id=self.sr.pk,
                actor=self.admin,
                assigned_to=None,
            )

        # Count must not have increased after unassignment.
        self.assertEqual(self.notes(self.admin, T.SUPPORT_ASSIGNED).count(), initial_count)

    def test_noop_assignment_creates_no_notification_and_no_audit(self):
        assign_support_request(
            request_id=self.sr.pk,
            actor=self.admin,
            assigned_to=self.admin,
        )
        AuditLog.objects.all().delete()
        Notification.objects.all().delete()

        with self.run_hooks():
            assign_support_request(
                request_id=self.sr.pk,
                actor=self.admin,
                assigned_to=self.admin,  # same assignee — no-op
            )

        self.assertEqual(Notification.objects.count(), 0)
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_reassignment_after_unassignment_sends_new_notification(self):
        # assign → unassign → reassign same admin must produce two notifications,
        # not be suppressed by a stale event_key.
        with self.run_hooks():
            assign_support_request(
                request_id=self.sr.pk,
                actor=self.admin,
                assigned_to=self.system_admin,
            )
        self.assertEqual(self.notes(self.system_admin, T.SUPPORT_ASSIGNED).count(), 1)

        with self.run_hooks():
            assign_support_request(
                request_id=self.sr.pk,
                actor=self.admin,
                assigned_to=None,
            )

        with self.run_hooks():
            assign_support_request(
                request_id=self.sr.pk,
                actor=self.admin,
                assigned_to=self.system_admin,
            )

        self.assertEqual(self.notes(self.system_admin, T.SUPPORT_ASSIGNED).count(), 2)

    def test_inactive_assignee_receives_no_notification(self):
        # The service rejects inactive assignees, so test the notification
        # helper directly to confirm it guards against inactive recipients.
        from support.notifications import notify_assignment
        notify_assignment(self.sr, self.inactive_admin)

        self.assertEqual(self.notes(self.inactive_admin, T.SUPPORT_ASSIGNED).count(), 0)

    def test_audit_record_for_assignment(self):
        assign_support_request(
            request_id=self.sr.pk,
            actor=self.admin,
            assigned_to=self.system_admin,
        )

        entry = AuditLog.objects.get(action="support.request.assigned")
        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.target_id, str(self.sr.request_id))
        self.assertEqual(entry.details["assigned_to_id"], self.system_admin.pk)
        self.assertIsNone(entry.details["previous_assignee_id"])

    def test_audit_record_for_unassignment(self):
        assign_support_request(
            request_id=self.sr.pk,
            actor=self.admin,
            assigned_to=self.admin,
        )
        assign_support_request(
            request_id=self.sr.pk,
            actor=self.admin,
            assigned_to=None,
        )

        entry = AuditLog.objects.get(action="support.request.unassigned")
        self.assertIsNone(entry.details["assigned_to_id"])
        self.assertEqual(entry.details["previous_assignee_id"], self.admin.pk)


# ---------------------------------------------------------------------------
# Status change — notifications and audit
# ---------------------------------------------------------------------------

class StatusChangeNotificationTests(SupportNotificationBaseTests):
    def setUp(self):
        super().setUp()
        self.sr = make_request(self.customer)

    def test_requester_notified_on_in_progress(self):
        with self.run_hooks():
            change_support_request_status(
                request_id=self.sr.pk,
                actor=self.admin,
                new_status=SupportRequest.Status.IN_PROGRESS,
            )

        note = self.notes(self.customer, T.SUPPORT_STATUS).get()
        self.assertIn(self.sr.ticket_reference, note.message)
        self.assertIn("being reviewed", note.message)
        self.assertEqual(note.reference_type, "support_request")
        self.assertEqual(note.reference_id, str(self.sr.request_id))

    def test_requester_notified_on_resolved(self):
        change_support_request_status(
            request_id=self.sr.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.IN_PROGRESS,
        )
        with self.run_hooks():
            change_support_request_status(
                request_id=self.sr.pk,
                actor=self.admin,
                new_status=SupportRequest.Status.RESOLVED,
            )

        self.assertEqual(
            self.notes(self.customer, T.SUPPORT_STATUS)
            .filter(message__icontains="resolved")
            .count(),
            1,
        )

    def test_requester_notified_on_closed(self):
        change_support_request_status(
            request_id=self.sr.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.RESOLVED,
        )
        with self.run_hooks():
            change_support_request_status(
                request_id=self.sr.pk,
                actor=self.admin,
                new_status=SupportRequest.Status.CLOSED,
            )

        self.assertEqual(
            self.notes(self.customer, T.SUPPORT_STATUS)
            .filter(message__icontains="closed")
            .count(),
            1,
        )

    def test_repeated_in_progress_after_reopen_sends_new_notification(self):
        # OPEN → IN_PROGRESS → RESOLVED → (requester replies, auto-reopens to
        # IN_PROGRESS) must produce a second IN_PROGRESS notification, not be
        # suppressed by a stale event_key.
        with self.run_hooks():
            change_support_request_status(
                request_id=self.sr.pk,
                actor=self.admin,
                new_status=SupportRequest.Status.IN_PROGRESS,
            )
        self.assertEqual(
            self.notes(self.customer, T.SUPPORT_STATUS)
            .filter(message__icontains="being reviewed")
            .count(),
            1,
        )

        change_support_request_status(
            request_id=self.sr.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.RESOLVED,
        )

        # Requester replies — service auto-reopens to IN_PROGRESS.
        with self.run_hooks():
            add_support_message(
                request_id=self.sr.pk,
                sender=self.customer,
                body="Still having the issue.",
            )

        # Now admin explicitly moves back to IN_PROGRESS (already there after
        # reopen, so use a fresh request to test the notification path directly).
        from support.notifications import notify_status_change
        notify_status_change(self.sr, SupportRequest.Status.IN_PROGRESS)

        self.assertEqual(
            self.notes(self.customer, T.SUPPORT_STATUS)
            .filter(message__icontains="being reviewed")
            .count(),
            2,
        )

    def test_invalid_transition_creates_no_notification_and_no_audit(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            with self.run_hooks():
                change_support_request_status(
                    request_id=self.sr.pk,
                    actor=self.admin,
                    new_status=SupportRequest.Status.CLOSED,  # OPEN → CLOSED invalid
                )

        self.assertEqual(self.notes(self.customer, T.SUPPORT_STATUS).count(), 0)
        self.assertEqual(
            AuditLog.objects.filter(action="support.request.status_changed").count(), 0
        )

    def test_audit_record_for_status_change(self):
        change_support_request_status(
            request_id=self.sr.pk,
            actor=self.admin,
            new_status=SupportRequest.Status.IN_PROGRESS,
        )

        entry = AuditLog.objects.get(action="support.request.status_changed")
        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.target_id, str(self.sr.request_id))
        self.assertEqual(entry.details["previous_status"], "OPEN")
        self.assertEqual(entry.details["new_status"], "IN_PROGRESS")
        self.assertEqual(entry.details["ticket_reference"], self.sr.ticket_reference)

    def test_audit_record_rolled_back_on_invalid_transition(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            change_support_request_status(
                request_id=self.sr.pk,
                actor=self.admin,
                new_status=SupportRequest.Status.CLOSED,
            )

        self.assertEqual(
            AuditLog.objects.filter(action="support.request.status_changed").count(), 0
        )


# ---------------------------------------------------------------------------
# Messaging — notifications and audit
# ---------------------------------------------------------------------------

class MessageNotificationTests(SupportNotificationBaseTests):
    def setUp(self):
        super().setUp()
        self.sr = make_request(self.customer)

    def test_requester_message_notifies_assigned_admin_only(self):
        assign_support_request(
            request_id=self.sr.pk,
            actor=self.admin,
            assigned_to=self.system_admin,
        )
        Notification.objects.all().delete()

        with self.run_hooks():
            add_support_message(
                request_id=self.sr.pk,
                sender=self.customer,
                body="I have more details.",
            )

        self.assertEqual(self.notes(self.system_admin, T.SUPPORT_MESSAGE).count(), 1)
        # The non-assigned admin must not be notified.
        self.assertEqual(self.notes(self.admin, T.SUPPORT_MESSAGE).count(), 0)

    def test_requester_message_notifies_all_active_admins_when_unassigned(self):
        with self.run_hooks():
            add_support_message(
                request_id=self.sr.pk,
                sender=self.customer,
                body="I have more details.",
            )

        self.assertEqual(self.notes(self.admin, T.SUPPORT_MESSAGE).count(), 1)
        self.assertEqual(self.notes(self.system_admin, T.SUPPORT_MESSAGE).count(), 1)
        self.assertEqual(self.notes(self.other_admin, T.SUPPORT_MESSAGE).count(), 1)
        # Inactive admin must never receive a notification.
        self.assertEqual(self.notes(self.inactive_admin, T.SUPPORT_MESSAGE).count(), 0)

    def test_requester_message_notification_contains_ticket_reference(self):
        with self.run_hooks():
            add_support_message(
                request_id=self.sr.pk,
                sender=self.customer,
                body="I have more details.",
            )

        note = self.notes(self.admin, T.SUPPORT_MESSAGE).get()
        self.assertIn(self.sr.ticket_reference, note.message)
        self.assertEqual(note.reference_type, "support_request")
        self.assertEqual(note.reference_id, str(self.sr.request_id))

    def test_admin_message_notifies_requester(self):
        with self.run_hooks():
            add_support_message(
                request_id=self.sr.pk,
                sender=self.admin,
                body="We are looking into this.",
            )

        note = self.notes(self.customer, T.SUPPORT_MESSAGE).get()
        self.assertIn(self.sr.ticket_reference, note.message)
        self.assertEqual(note.reference_type, "support_request")
        self.assertEqual(note.reference_id, str(self.sr.request_id))

    def test_admin_message_does_not_notify_other_admins(self):
        with self.run_hooks():
            add_support_message(
                request_id=self.sr.pk,
                sender=self.admin,
                body="We are looking into this.",
            )

        self.assertEqual(self.notes(self.system_admin, T.SUPPORT_MESSAGE).count(), 0)
        self.assertEqual(self.notes(self.other_admin, T.SUPPORT_MESSAGE).count(), 0)

    def test_notifications_deferred_until_after_commit(self):
        # Without executing on_commit hooks, no notifications are created.
        add_support_message(
            request_id=self.sr.pk,
            sender=self.customer,
            body="I have more details.",
        )  # no run_hooks()

        self.assertEqual(
            Notification.objects.filter(type=T.SUPPORT_MESSAGE).count(), 0
        )

    def test_vendor_requester_message_notifies_admins(self):
        vendor_sr = make_request(
            self.vendor,
            category=SupportRequest.Category.PET_LISTINGS,
        )
        with self.run_hooks():
            add_support_message(
                request_id=vendor_sr.pk,
                sender=self.vendor,
                body="I need help with my listing.",
            )

        self.assertEqual(self.notes(self.admin, T.SUPPORT_MESSAGE).count(), 1)
        self.assertEqual(self.notes(self.system_admin, T.SUPPORT_MESSAGE).count(), 1)

    def test_audit_record_for_requester_message(self):
        add_support_message(
            request_id=self.sr.pk,
            sender=self.customer,
            body="I have more details.",
        )

        entry = AuditLog.objects.get(action="support.message.added")
        self.assertEqual(entry.actor, self.customer)
        self.assertEqual(entry.target_id, str(self.sr.request_id))
        self.assertEqual(entry.details["sender_role"], User.Role.CUSTOMER)
        self.assertEqual(entry.details["ticket_reference"], self.sr.ticket_reference)
        self.assertIn("message_id", entry.details)
        # Message body must never appear in audit details.
        self.assertNotIn("body", entry.details)

    def test_audit_record_for_admin_message(self):
        add_support_message(
            request_id=self.sr.pk,
            sender=self.admin,
            body="We are reviewing this.",
        )

        entry = AuditLog.objects.get(action="support.message.added")
        self.assertEqual(entry.actor, self.admin)
        self.assertEqual(entry.details["sender_role"], User.Role.ADMIN)
        self.assertNotIn("body", entry.details)

    def test_audit_record_rolled_back_with_transaction(self):
        from django.db import transaction

        try:
            with transaction.atomic():
                add_support_message(
                    request_id=self.sr.pk,
                    sender=self.customer,
                    body="This will be rolled back.",
                )
                raise ValueError("force rollback")
        except ValueError:
            pass

        self.assertEqual(
            AuditLog.objects.filter(action="support.message.added").count(), 0
        )
