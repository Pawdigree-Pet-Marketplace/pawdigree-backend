from unittest.mock import patch

from django.core import mail
from django.db import transaction
from django.test import TestCase, TransactionTestCase

from accounts.models import User
from adoptions.models import AdoptionApplication
from adoptions.services import decide_adoption_application
from businesses.models import Business
from notification.models import Notification
from pets.models import Pet


def create_adoption_data():
    customer = User.objects.create_user(
        username="workflow_customer",
        email="workflow-customer@example.com",
        password="TestPassword123!",
        role=User.Role.CUSTOMER,
    )
    vendor = User.objects.create_user(
        username="workflow_vendor",
        email="workflow-vendor@example.com",
        password="TestPassword123!",
        role=User.Role.VENDOR,
    )
    admin = User.objects.create_user(
        username="workflow_admin",
        email="workflow-admin@example.com",
        password="TestPassword123!",
        role=User.Role.ADMIN,
    )
    business = Business.objects.create(
        vendor=vendor,
        name="Workflow Paws",
        description="Pet adoption services.",
        contact="0700000000",
        email="workflow-business@example.com",
        address="1 Main Street",
        city_district="Kampala",
        business_type=Business.BusinessType.PET_SALE_ADOPTION,
        verification_status=Business.VerificationStatus.APPROVED,
    )
    pet = Pet.objects.create(
        vendor=vendor,
        business=business,
        name="Milo",
        age=6,
        gender=Pet.Gender.MALE,
        size=Pet.Size.MEDIUM,
        listing_type=Pet.ListingType.ADOPTION,
        approved=True,
        adoption_status=Pet.AdoptionStatus.AVAILABLE,
    )
    application = AdoptionApplication.objects.create(
        pet=pet,
        customer=customer,
        home_type=AdoptionApplication.HomeType.HOUSE,
        previous_pet_experience=AdoptionApplication.Experience.SOME,
        message="I would love to adopt Milo.",
    )
    return customer, vendor, admin, pet, application


def customer_decision_notifications(application):
    return Notification.objects.filter(
        user=application.customer,
        type=Notification.Type.ADOPTION_UPDATE,
        reference_type="adoption",
        reference_id=str(application.pk),
    )


class AdoptionApprovedEmailWorkflowTests(TestCase):
    def setUp(self):
        mail.outbox.clear()
        (
            self.customer,
            self.vendor,
            self.admin,
            self.pet,
            self.application,
        ) = create_adoption_data()

    def test_vendor_approval_emails_customer_after_commit_and_notifies_customer(self):
        with patch(
            "adoptions.services.send_adoption_application_approved_email"
        ) as send_approval_email:
            with self.captureOnCommitCallbacks(execute=True):
                result = decide_adoption_application(
                    self.application.pk,
                    self.vendor,
                    AdoptionApplication.Status.APPROVED,
                )

        self.assertEqual(result.status, AdoptionApplication.Status.APPROVED)
        self.assertEqual(result.decided_by, self.vendor)
        self.application.refresh_from_db()
        self.assertEqual(
            self.application.status,
            AdoptionApplication.Status.APPROVED,
        )
        self.pet.refresh_from_db()
        self.assertEqual(self.pet.adoption_status, Pet.AdoptionStatus.ADOPTED)

        approval_notification = customer_decision_notifications(
            self.application
        ).get()
        self.assertIn("approved", approval_notification.message.lower())
        send_approval_email.assert_called_once_with(self.application)
        self.assertEqual(mail.outbox, [])

    def test_vendor_rejection_sends_existing_notification_without_approval_email(self):
        with patch(
            "adoptions.services.send_adoption_application_approved_email"
        ) as send_approval_email:
            with self.captureOnCommitCallbacks(execute=True):
                result = decide_adoption_application(
                    self.application.pk,
                    self.vendor,
                    AdoptionApplication.Status.REJECTED,
                    "Not a suitable match.",
                )

        self.assertEqual(result.status, AdoptionApplication.Status.REJECTED)
        rejection_notification = customer_decision_notifications(
            self.application
        ).get()
        self.assertIn("not approved", rejection_notification.message.lower())
        self.assertIn("Not a suitable match.", rejection_notification.message)
        self.pet.refresh_from_db()
        self.assertEqual(self.pet.adoption_status, Pet.AdoptionStatus.AVAILABLE)
        send_approval_email.assert_not_called()
        self.assertEqual(mail.outbox, [])

    def test_admin_approval_keeps_notifications_without_customer_approval_email(self):
        with patch(
            "adoptions.services.send_adoption_application_approved_email"
        ) as send_approval_email:
            with self.captureOnCommitCallbacks(execute=True):
                result = decide_adoption_application(
                    self.application.pk,
                    self.admin,
                    AdoptionApplication.Status.APPROVED,
                )

        self.assertEqual(result.status, AdoptionApplication.Status.APPROVED)
        customer_notification = customer_decision_notifications(
            self.application
        ).get()
        self.assertIn("approved", customer_notification.message.lower())
        vendor_notification = Notification.objects.get(
            user=self.vendor,
            type=Notification.Type.ADOPTION_UPDATE,
            reference_type="adoption",
            reference_id=str(self.application.pk),
        )
        self.assertIn("administrator approved", vendor_notification.message.lower())
        self.pet.refresh_from_db()
        self.assertEqual(self.pet.adoption_status, Pet.AdoptionStatus.ADOPTED)
        send_approval_email.assert_not_called()
        self.assertEqual(mail.outbox, [])


class AdoptionApprovedEmailRollbackTests(TransactionTestCase):
    def setUp(self):
        mail.outbox.clear()
        (
            self.customer,
            self.vendor,
            self.admin,
            self.pet,
            self.application,
        ) = create_adoption_data()

    def test_outer_transaction_rollback_discards_email_and_notification_callbacks(self):
        class RollBackApproval(Exception):
            pass

        with patch(
            "adoptions.services.send_adoption_application_approved_email"
        ) as send_approval_email:
            with self.assertRaises(RollBackApproval):
                with transaction.atomic():
                    result = decide_adoption_application(
                        self.application.pk,
                        self.vendor,
                        AdoptionApplication.Status.APPROVED,
                    )
                    self.assertEqual(
                        result.status,
                        AdoptionApplication.Status.APPROVED,
                    )
                    raise RollBackApproval

        self.application.refresh_from_db()
        self.pet.refresh_from_db()
        self.assertEqual(
            self.application.status,
            AdoptionApplication.Status.PENDING,
        )
        self.assertIsNone(self.application.decided_at)
        self.assertEqual(
            self.pet.adoption_status,
            Pet.AdoptionStatus.AVAILABLE,
        )
        self.assertEqual(
            customer_decision_notifications(self.application).count(),
            0,
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.vendor,
                type=Notification.Type.ADOPTION_UPDATE,
                reference_type="adoption",
                reference_id=str(self.application.pk),
            ).count(),
            0,
        )
        send_approval_email.assert_not_called()
        self.assertEqual(mail.outbox, [])