from decimal import Decimal

from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from audit.models import AuditLog

from .models import WalletEntry, Withdrawal
from .services import wallet_balances
from .test_withdrawals import KEY, make_business, make_method, make_user
from .withdrawal_services import request_withdrawal


@override_settings(WALLET_ENCRYPTION_KEYS=(KEY,))
class AdminWithdrawalEndpointTests(APITestCase):
    def setUp(self):
        self.vendor = make_user("endpoint_vendor", User.Role.VENDOR)
        self.admin = make_user("endpoint_admin", User.Role.ADMIN)
        self.business = make_business(self.vendor, "Endpoint Shop", "92")
        method = make_method(self.vendor)
        WalletEntry.objects.create(
            vendor=self.vendor,
            business=self.business,
            entry_type=WalletEntry.Type.EARNING,
            status=WalletEntry.Status.AVAILABLE,
            gross_amount=Decimal(200000),
            net_amount=Decimal(200000),
        )
        self.withdrawal = request_withdrawal(
            self.vendor, self.business, "100000", method
        )

    def url(self, name, pk=None):
        return reverse(name, args=[pk or self.withdrawal.pk])

    def available(self):
        return wallet_balances(self.vendor, self.business)["available"]

    def test_anonymous_is_refused(self):
        response = self.client.get(reverse("admin-withdrawal-list"))
        self.assertEqual(response.status_code, 401)

    def test_vendor_is_refused_everywhere(self):
        self.client.force_authenticate(self.vendor)
        self.assertEqual(self.client.get(reverse("admin-withdrawal-list")).status_code, 403)
        self.assertEqual(
            self.client.get(self.url("admin-withdrawal-detail")).status_code, 403
        )
        self.assertEqual(
            self.client.post(self.url("admin-withdrawal-approve")).status_code, 403
        )
        self.withdrawal.refresh_from_db()
        self.assertEqual(self.withdrawal.status, Withdrawal.Status.REQUESTED)

    def test_admin_list_is_masked_and_filterable(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(reverse("admin-withdrawal-list"))
        self.assertEqual(response.status_code, 200)
        row = response.data["results"][0]
        self.assertEqual(row["id"], self.withdrawal.pk)
        self.assertEqual(row["vendor_email"], self.vendor.email)
        self.assertEqual(row["masked_account"], "****3456")
        self.assertNotIn("account_number", row)

        paid = self.client.get(reverse("admin-withdrawal-list"), {"status": "PAID"})
        self.assertEqual(paid.data["count"], 0)
        requested = self.client.get(
            reverse("admin-withdrawal-list"), {"status": "REQUESTED"}
        )
        self.assertEqual(requested.data["count"], 1)
        bad = self.client.get(reverse("admin-withdrawal-list"), {"status": "NOPE"})
        self.assertEqual(bad.status_code, 400)

    def test_detail_shows_the_full_number_and_is_audited(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get(self.url("admin-withdrawal-detail"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["account_number"], "0772123456")
        self.assertTrue(
            AuditLog.objects.filter(action="withdrawal.account_viewed").exists()
        )

    def test_approve(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(self.url("admin-withdrawal-approve"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "APPROVED")
        self.assertEqual(response.data["reviewed_by_email"], self.admin.email)
        again = self.client.post(self.url("admin-withdrawal-approve"))
        self.assertEqual(again.status_code, 400)

    def test_reject_needs_a_reason_then_returns_the_money(self):
        self.client.force_authenticate(self.admin)
        missing = self.client.post(self.url("admin-withdrawal-reject"), {})
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(self.available(), Decimal(100000))

        response = self.client.post(
            self.url("admin-withdrawal-reject"), {"reason": "Wrong account name"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "REJECTED")
        self.assertEqual(response.data["rejection_reason"], "Wrong account name")
        self.assertEqual(self.available(), Decimal(200000))

    def test_mark_paid_needs_approval_and_a_reference(self):
        self.client.force_authenticate(self.admin)
        early = self.client.post(
            self.url("admin-withdrawal-mark-paid"), {"transfer_reference": "TXN-1"}
        )
        self.assertEqual(early.status_code, 400)

        self.client.post(self.url("admin-withdrawal-approve"))
        blank = self.client.post(self.url("admin-withdrawal-mark-paid"), {})
        self.assertEqual(blank.status_code, 400)

        response = self.client.post(
            self.url("admin-withdrawal-mark-paid"), {"transfer_reference": "TXN-1"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "PAID")
        self.assertEqual(response.data["transfer_reference"], "TXN-1")
        self.assertEqual(self.available(), Decimal(100000))

    def test_unknown_withdrawal_is_404(self):
        self.client.force_authenticate(self.admin)
        for name in ("admin-withdrawal-approve", "admin-withdrawal-detail"):
            method = self.client.get if name.endswith("detail") else self.client.post
            self.assertEqual(method(self.url(name, 999999)).status_code, 404)

    def test_system_admin_can_review_too(self):
        system_admin = make_user("endpoint_system_admin", User.Role.SYSTEM_ADMIN)
        self.client.force_authenticate(system_admin)
        listing = self.client.get(reverse("admin-withdrawal-list"))
        self.assertEqual(listing.status_code, 200)
        response = self.client.post(self.url("admin-withdrawal-approve"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["reviewed_by_email"], system_admin.email)
