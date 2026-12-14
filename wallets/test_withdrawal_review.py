from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework.exceptions import ValidationError

from accounts.models import User
from audit.models import AuditLog
from notification.models import Notification

from .models import WalletEntry, Withdrawal
from .services import wallet_balances
from .test_withdrawals import KEY, make_business, make_method, make_user
from .withdrawal_review import (
    approve_withdrawal,
    mark_withdrawal_paid,
    reject_withdrawal,
)
from .withdrawal_services import request_withdrawal

T = Notification.Type


@override_settings(WALLET_ENCRYPTION_KEYS=(KEY,))
class WithdrawalReviewTests(TestCase):
    def setUp(self):
        self.vendor = make_user("review_vendor", User.Role.VENDOR)
        self.admin = make_user("review_admin", User.Role.ADMIN)
        self.business = make_business(self.vendor, "Review Shop", "91")
        self.method = make_method(self.vendor)
        WalletEntry.objects.create(
            vendor=self.vendor,
            business=self.business,
            entry_type=WalletEntry.Type.EARNING,
            status=WalletEntry.Status.AVAILABLE,
            gross_amount=Decimal(200000),
            net_amount=Decimal(200000),
        )

    def available(self):
        return wallet_balances(self.vendor, self.business)["available"]

    def make_request(self, amount="100000"):
        with self.captureOnCommitCallbacks(execute=True):
            return request_withdrawal(
                self.vendor, self.business, amount, self.method
            )

    def vendor_notes(self, notification_type):
        return Notification.objects.filter(user=self.vendor, type=notification_type)

    def test_request_notifies_admins(self):
        self.make_request()
        notes = Notification.objects.filter(
            user=self.admin, type=T.WITHDRAWAL_REQUESTED
        )
        self.assertEqual(notes.count(), 1)

    def test_approve_marks_reviewer_and_keeps_money_reserved(self):
        withdrawal = self.make_request()
        with self.captureOnCommitCallbacks(execute=True):
            approve_withdrawal(withdrawal.pk, self.admin)
        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, Withdrawal.Status.APPROVED)
        self.assertEqual(withdrawal.reviewed_by, self.admin)
        self.assertIsNotNone(withdrawal.reviewed_at)
        self.assertEqual(self.available(), Decimal(100000))
        self.assertEqual(self.vendor_notes(T.WITHDRAWAL_APPROVED).count(), 1)
        self.assertTrue(AuditLog.objects.filter(action="withdrawal.approved").exists())

    def test_approve_twice_is_refused(self):
        withdrawal = self.make_request()
        approve_withdrawal(withdrawal.pk, self.admin)
        with self.assertRaises(ValidationError):
            approve_withdrawal(withdrawal.pk, self.admin)

    def test_reject_needs_a_reason(self):
        withdrawal = self.make_request()
        for reason in ("", "   ", None):
            with self.assertRaises(ValidationError):
                reject_withdrawal(withdrawal.pk, self.admin, reason)
        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, Withdrawal.Status.REQUESTED)
        self.assertEqual(self.available(), Decimal(100000))

    def test_reject_returns_the_money(self):
        withdrawal = self.make_request()
        with self.captureOnCommitCallbacks(execute=True):
            reject_withdrawal(withdrawal.pk, self.admin, "Wrong account name")
        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, Withdrawal.Status.REJECTED)
        self.assertEqual(withdrawal.rejection_reason, "Wrong account name")
        self.assertEqual(self.available(), Decimal(200000))
        rows = WalletEntry.objects.filter(withdrawal=withdrawal)
        self.assertEqual(sum(row.net_amount for row in rows), Decimal(0))
        note = self.vendor_notes(T.WITHDRAWAL_REJECTED).get()
        self.assertIn("Wrong account name", note.message)
        self.assertTrue(AuditLog.objects.filter(action="withdrawal.rejected").exists())

    def test_reject_is_allowed_after_approval(self):
        withdrawal = self.make_request()
        approve_withdrawal(withdrawal.pk, self.admin)
        reject_withdrawal(withdrawal.pk, self.admin, "Details did not check out")
        self.assertEqual(self.available(), Decimal(200000))

    def test_vendor_can_request_again_after_a_rejection(self):
        withdrawal = self.make_request()
        reject_withdrawal(withdrawal.pk, self.admin, "Try again")
        again = self.make_request("60000")
        self.assertEqual(again.status, Withdrawal.Status.REQUESTED)
        self.assertEqual(self.available(), Decimal(140000))

    def test_mark_paid_needs_approval_first(self):
        withdrawal = self.make_request()
        with self.assertRaises(ValidationError):
            mark_withdrawal_paid(withdrawal.pk, self.admin, "TXN-1")

    def test_mark_paid_needs_a_reference(self):
        withdrawal = self.make_request()
        approve_withdrawal(withdrawal.pk, self.admin)
        for reference in ("", "  ", None):
            with self.assertRaises(ValidationError):
                mark_withdrawal_paid(withdrawal.pk, self.admin, reference)

    def test_mark_paid_records_the_transfer(self):
        withdrawal = self.make_request()
        approve_withdrawal(withdrawal.pk, self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            mark_withdrawal_paid(withdrawal.pk, self.admin, "TXN-123")
        withdrawal.refresh_from_db()
        self.assertEqual(withdrawal.status, Withdrawal.Status.PAID)
        self.assertEqual(withdrawal.transfer_reference, "TXN-123")
        self.assertIsNotNone(withdrawal.paid_at)
        self.assertEqual(self.available(), Decimal(100000))
        self.assertEqual(self.vendor_notes(T.WITHDRAWAL_PAID).count(), 1)
        self.assertTrue(AuditLog.objects.filter(action="withdrawal.paid").exists())

    def test_a_paid_withdrawal_cannot_be_rejected(self):
        withdrawal = self.make_request()
        approve_withdrawal(withdrawal.pk, self.admin)
        mark_withdrawal_paid(withdrawal.pk, self.admin, "TXN-9")
        with self.assertRaises(ValidationError):
            reject_withdrawal(withdrawal.pk, self.admin, "Too late")
        self.assertEqual(self.available(), Decimal(100000))

    def test_unknown_withdrawal_is_not_found(self):
        from rest_framework.exceptions import NotFound

        with self.assertRaises(NotFound):
            approve_withdrawal(999999, self.admin)
