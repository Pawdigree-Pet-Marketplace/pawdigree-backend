from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from unittest.mock import patch

from django.core import mail
from django.db import close_old_connections, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditLog
from businesses.models import Business
from notification.models import Notification
from pets.models import Pet


def create_approval_data(*, approved=False, is_active=True):
    vendor = User.objects.create_user(
        username="approval_vendor",
        email="approval-vendor@example.com",
        password="TestPassword123!",
        role=User.Role.VENDOR,
    )
    admin = User.objects.create_user(
        username="approval_admin",
        email="approval-admin@example.com",
        password="TestPassword123!",
        role=User.Role.ADMIN,
    )
    business = Business.objects.create(
        vendor=vendor,
        name="Approval Paws",
        description="Pet adoption and sales.",
        contact="0700000000",
        email="business@example.com",
        address="1 Main Street",
        city_district="Kampala",
        business_type=Business.BusinessType.PET_SALE_ADOPTION,
        verification_status=Business.VerificationStatus.APPROVED,
    )
    pet = create_pet(vendor, business, approved=approved, is_active=is_active)
    return vendor, admin, business, pet


def create_pet(vendor, business, *, approved=False, is_active=True):
    return Pet.objects.create(
        vendor=vendor,
        business=business,
        name="Milo",
        age=6,
        gender=Pet.Gender.MALE,
        size=Pet.Size.SMALL,
        approved=approved,
        is_active=is_active,
    )


def approval_url(pet_id):
    return reverse("pet-admin-approve", kwargs={"pk": pet_id})


def approved_notifications(pet):
    return Notification.objects.filter(
        user=pet.vendor,
        business=pet.business,
        type=Notification.Type.LISTING_APPROVED,
        reference_type="pet",
        reference_id=str(pet.pk),
    )


class PetApprovalWorkflowTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        self.vendor, self.admin, self.business, self.pet = create_approval_data()
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_successful_approval_records_and_notifies_once(self):
        with patch(
            "pets.notifications.send_pet_listing_approved_email"
        ) as send_approval_email:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(approval_url(self.pet.pk))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.pet.refresh_from_db()
        self.assertTrue(self.pet.approved)
        self.assertEqual(self.pet.rejection_reason, "")
        self.assertEqual(self.pet.reviewed_by, self.admin)
        self.assertIsNotNone(self.pet.reviewed_at)

        self.assertEqual(
            AuditLog.objects.filter(action="pet.approved").count(), 1
        )
        self.assertEqual(approved_notifications(self.pet).count(), 1)
        send_approval_email.assert_called_once()
        self.assertEqual(
            send_approval_email.call_args.args[0].pk,
            self.pet.pk,
        )

    def test_repeated_approval_has_no_additional_side_effects(self):
        with patch(
            "pets.notifications.send_pet_listing_approved_email"
        ) as send_approval_email:
            with self.captureOnCommitCallbacks(execute=True):
                first_response = self.client.post(approval_url(self.pet.pk))

            self.assertEqual(first_response.status_code, status.HTTP_200_OK)
            self.assertEqual(send_approval_email.call_count, 1)

            with self.captureOnCommitCallbacks(execute=True):
                second_response = self.client.post(approval_url(self.pet.pk))

        self.assertEqual(second_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            AuditLog.objects.filter(action="pet.approved").count(), 1
        )
        self.assertEqual(approved_notifications(self.pet).count(), 1)
        self.assertEqual(send_approval_email.call_count, 1)

    def test_permission_and_lookup_failures_have_no_approval_side_effects(self):
        inactive_pet = create_pet(
            self.vendor, self.business, is_active=False
        )

        with patch(
            "pets.notifications.send_pet_listing_approved_email"
        ) as send_approval_email:
            self.client.force_authenticate(user=self.vendor)
            vendor_response = self.client.post(approval_url(self.pet.pk))

            self.client.force_authenticate(user=self.admin)
            missing_response = self.client.post(approval_url(99999999))
            inactive_response = self.client.post(
                approval_url(inactive_pet.pk)
            )

        self.assertEqual(vendor_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(missing_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(inactive_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(AuditLog.objects.filter(action="pet.approved").count(), 0)
        self.assertEqual(
            Notification.objects.filter(
                type=Notification.Type.LISTING_APPROVED
            ).count(),
            0,
        )
        send_approval_email.assert_not_called()
        self.assertEqual(mail.outbox, [])

    def test_rejection_keeps_generic_email_and_in_app_notification(self):
        with patch(
            "pets.notifications.send_pet_listing_approved_email"
        ) as send_approval_email:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    reverse("pet-admin-reject", kwargs={"pk": self.pet.pk}),
                    {"reason": "Please update the photos."},
                    format="json",
                )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            Notification.objects.filter(
                user=self.vendor,
                type=Notification.Type.LISTING_REJECTED,
                reference_id=str(self.pet.pk),
            ).count(),
            1,
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.vendor.email])
        self.assertIn("needs changes", mail.outbox[0].subject)
        self.assertIn("Please update the photos.", mail.outbox[0].body)
        send_approval_email.assert_not_called()

    def test_vendor_submission_and_edit_do_not_send_approval_email(self):
        submission_data = {
            "business": str(self.business.pk),
            "listing_type": Pet.ListingType.ADOPTION,
            "name": "New Puppy",
            "species": "Dog",
            "age": 4,
            "gender": Pet.Gender.FEMALE,
            "size": Pet.Size.SMALL,
            "description": "Friendly and playful.",
        }

        with patch(
            "pets.notifications.send_pet_listing_approved_email"
        ) as send_approval_email:
            self.client.force_authenticate(user=self.vendor)
            submission_response = self.client.post(
                reverse("pet-list"), submission_data, format="json"
            )
            approved_pet = create_pet(
                self.vendor, self.business, approved=True
            )
            edit_response = self.client.patch(
                reverse("pet-update", kwargs={"pk": approved_pet.pk}),
                {"name": "Milo Updated"},
                format="json",
            )

        self.assertEqual(
            submission_response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertEqual(edit_response.status_code, status.HTTP_200_OK)
        approved_pet.refresh_from_db()
        self.assertFalse(approved_pet.approved)
        send_approval_email.assert_not_called()
        self.assertEqual(mail.outbox, [])

    def test_admin_created_approved_listing_does_not_send_approval_email(self):
        create_data = {
            "business": str(self.business.pk),
            "listing_type": Pet.ListingType.ADOPTION,
            "name": "Admin Created Puppy",
            "species": "Dog",
            "age": 4,
            "gender": Pet.Gender.FEMALE,
            "size": Pet.Size.SMALL,
            "description": "Created by the admin.",
        }

        with patch(
            "pets.notifications.send_pet_listing_approved_email"
        ) as send_approval_email:
            response = self.client.post(
                reverse("pet-admin-list"), create_data, format="json"
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created_pet = Pet.objects.get(pk=response.data["pet_id"])
        self.assertTrue(created_pet.approved)
        send_approval_email.assert_not_called()
        self.assertEqual(mail.outbox, [])


class PetApprovalTransactionTests(TransactionTestCase):
    def setUp(self):
        mail.outbox.clear()
        self.vendor, self.admin, self.business, self.pet = create_approval_data()
        self.client = APIClient()
        self.client.force_authenticate(user=self.admin)

    def test_outer_transaction_rollback_discards_approval_callback(self):
        class RollBackApproval(Exception):
            pass

        with patch(
            "pets.notifications.send_pet_listing_approved_email"
        ) as send_approval_email:
            with self.assertRaises(RollBackApproval):
                with transaction.atomic():
                    response = self.client.post(approval_url(self.pet.pk))
                    self.assertEqual(response.status_code, status.HTTP_200_OK)
                    raise RollBackApproval

        self.pet.refresh_from_db()
        self.assertFalse(self.pet.approved)
        self.assertEqual(AuditLog.objects.filter(action="pet.approved").count(), 0)
        self.assertEqual(approved_notifications(self.pet).count(), 0)
        send_approval_email.assert_not_called()
        self.assertEqual(mail.outbox, [])


class PetApprovalConcurrencyTests(TransactionTestCase):
    def setUp(self):
        mail.outbox.clear()
        self.vendor, self.admin, self.business, self.pet = create_approval_data()

    def test_concurrent_approval_requests_are_serialized(self):
        from django.db import connection

        if (
            connection.vendor != "postgresql"
            or not connection.features.has_select_for_update
        ):
            self.skipTest(
                "Concurrent approval locking requires PostgreSQL row locks."
            )

        lock_queries_seen = Event()
        lock_query_guard = Lock()
        lock_query_count = 0

        def approve_in_thread():
            nonlocal lock_query_count
            close_old_connections()
            db_connection = connections["default"]

            def signal_locked_pet_query(execute, sql, params, many, context):
                nonlocal lock_query_count
                normalized_sql = sql.upper()
                if "FOR UPDATE" in normalized_sql and "PETS_PET" in normalized_sql:
                    with lock_query_guard:
                        lock_query_count += 1
                        if lock_query_count == 2:
                            lock_queries_seen.set()
                return execute(sql, params, many, context)

            client = APIClient()
            client.force_authenticate(user=self.admin)
            try:
                with db_connection.execute_wrapper(signal_locked_pet_query):
                    response = client.post(approval_url(self.pet.pk))
                return response.status_code
            finally:
                db_connection.close()

        with patch(
            "pets.notifications.send_pet_listing_approved_email"
        ) as send_approval_email:
            executor = ThreadPoolExecutor(max_workers=2)
            try:
                with transaction.atomic():
                    Pet.objects.select_for_update().get(pk=self.pet.pk)
                    responses = [
                        executor.submit(approve_in_thread)
                        for _ in range(2)
                    ]
                    both_requests_waiting = lock_queries_seen.wait(timeout=15)

                self.assertTrue(
                    both_requests_waiting,
                    "Both requests should reach the locked pet query before release.",
                )
                response_statuses = [
                    response.result(timeout=15) for response in responses
                ]
            finally:
                executor.shutdown(wait=True, cancel_futures=True)

            self.assertCountEqual(
                response_statuses,
                [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST],
            )
            self.assertEqual(
                AuditLog.objects.filter(action="pet.approved").count(), 1
            )
            self.assertEqual(approved_notifications(self.pet).count(), 1)
            self.assertEqual(send_approval_email.call_count, 1)
