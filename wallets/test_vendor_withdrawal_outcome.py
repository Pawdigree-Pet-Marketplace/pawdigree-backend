from decimal import Decimal

from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User

from .models import WalletEntry
from .test_withdrawals import KEY, make_business, make_method, make_user
from .withdrawal_review import (
    approve_withdrawal,
    mark_withdrawal_paid,
    reject_withdrawal,
)
from .withdrawal_services import request_withdrawal


@override_settings(WALLET_ENCRYPTION_KEYS=(KEY,))
class VendorWithdrawalOutcomeTests(APITestCase):
    def setUp(self):
        self.vendor = make_user("outcome_vendor", User.Role.VENDOR)
        self.admin = make_user("outcome_admin", User.Role.ADMIN)
        self.business = make_business(self.vendor, "Outcome Shop", "94")
        self.method = make_method(self.vendor)
        WalletEntry.objects.create(
            vendor=self.vendor,
            business=self.business,
            entry_type=WalletEntry.Type.EARNING,
            status=WalletEntry.Status.AVAILABLE,
            gross_amount=Decimal(200000),
            net_amount=Decimal(200000),
        )
        self.withdrawal = request_withdrawal(
            self.vendor, self.business, "100000", self.method
        )
        self.client.force_authenticate(self.vendor)

    def detail(self):
        url = reverse("vendor-withdrawal-detail", args=[self.withdrawal.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response.data

    def test_open_request_has_empty_outcome_fields(self):
        data = self.detail()
        self.assertEqual(data["rejection_reason"], "")
        self.assertEqual(data["transfer_reference"], "")
        self.assertIsNone(data["paid_at"])

    def test_rejection_reason_is_shown_to_the_vendor(self):
        reject_withdrawal(self.withdrawal.pk, self.admin, "Wrong account name")
        data = self.detail()
        self.assertEqual(data["status"], "REJECTED")
        self.assertEqual(data["rejection_reason"], "Wrong account name")

    def test_transfer_reference_and_paid_at_are_shown_once_paid(self):
        approve_withdrawal(self.withdrawal.pk, self.admin)
        mark_withdrawal_paid(self.withdrawal.pk, self.admin, "TXN-777")
        data = self.detail()
        self.assertEqual(data["status"], "PAID")
        self.assertEqual(data["transfer_reference"], "TXN-777")
        self.assertIsNotNone(data["paid_at"])

    def test_vendor_list_has_the_same_fields_and_no_admin_only_ones(self):
        response = self.client.get(reverse("vendor-withdrawals"))
        self.assertEqual(response.status_code, 200)
        row = response.data["results"][0]
        for key in ("rejection_reason", "transfer_reference", "paid_at"):
            self.assertIn(key, row)
        for key in ("account_number", "reviewed_by", "reviewed_by_email"):
            self.assertNotIn(key, row)
