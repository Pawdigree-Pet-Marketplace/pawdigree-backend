from decimal import Decimal

from django.conf import settings
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User

from .models import WalletEntry, Withdrawal
from .test_withdrawals import KEY, make_business, make_method, make_user
from .withdrawal_services import request_withdrawal


@override_settings(WALLET_ENCRYPTION_KEYS=(KEY,))
class AdminWithdrawalSummaryTests(APITestCase):
    def setUp(self):
        self.admin = make_user("summary_admin", User.Role.ADMIN)
        self.vendor = make_user("summary_vendor", User.Role.VENDOR)
        self.business = make_business(self.vendor, "Summary Shop", "93")
        self.other_business = make_business(self.vendor, "Summary Shop Two", "94")
        self.method = make_method(self.vendor)
        for business in (self.business, self.other_business):
            WalletEntry.objects.create(
                vendor=self.vendor,
                business=business,
                entry_type=WalletEntry.Type.EARNING,
                status=WalletEntry.Status.AVAILABLE,
                gross_amount=Decimal(700000),
                net_amount=Decimal(700000),
            )
        self.url = reverse("admin-withdrawal-summary")

    def make_withdrawal(self, amount, status, business=None):
        # A business can have only one open request at a time, so each
        # withdrawal is moved to its final status before the next is made.
        withdrawal = request_withdrawal(
            self.vendor, business or self.business, amount, self.method
        )
        Withdrawal.objects.filter(pk=withdrawal.pk).update(status=status)
        return withdrawal

    def amount(self, response, key):
        return Decimal(str(response.data[key]))

    def test_totals_are_summed_per_status(self):
        S = Withdrawal.Status
        self.make_withdrawal("100000", S.PAID)
        self.make_withdrawal("110000", S.PAID)
        self.make_withdrawal("130000", S.REJECTED)
        self.make_withdrawal("120000", S.APPROVED)
        self.make_withdrawal("140000", S.REQUESTED, self.other_business)

        self.client.force_authenticate(user=self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["currency"], settings.PAYMENT_CURRENCY)
        self.assertEqual(self.amount(response, "requested"), Decimal("140000"))
        self.assertEqual(self.amount(response, "approved"), Decimal("120000"))
        self.assertEqual(self.amount(response, "paid"), Decimal("210000"))
        self.assertNotIn("rejected", response.data)

    def test_no_withdrawals_gives_zero_totals(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        for key in ("requested", "approved", "paid"):
            self.assertEqual(self.amount(response, key), Decimal("0"))

    def test_vendor_is_forbidden(self):
        self.client.force_authenticate(user=self.vendor)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_anonymous_is_unauthorized(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
