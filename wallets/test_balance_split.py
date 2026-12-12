from decimal import Decimal

from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User

from .models import WalletEntry
from .services import wallet_balances
from .test_withdrawals import KEY, make_business, make_method, make_user
from .withdrawal_review import (
    approve_withdrawal,
    mark_withdrawal_paid,
    reject_withdrawal,
)
from .withdrawal_services import request_withdrawal


@override_settings(WALLET_ENCRYPTION_KEYS=(KEY,))
class PaidAndReservedTests(APITestCase):
    def setUp(self):
        self.vendor = make_user("split_vendor", User.Role.VENDOR)
        self.admin = make_user("split_admin", User.Role.ADMIN)
        self.business = make_business(self.vendor, "Split Shop", "93")
        self.method = make_method(self.vendor)
        WalletEntry.objects.create(
            vendor=self.vendor,
            business=self.business,
            entry_type=WalletEntry.Type.EARNING,
            status=WalletEntry.Status.AVAILABLE,
            gross_amount=Decimal(200000),
            net_amount=Decimal(200000),
        )

    def figures(self):
        balances = wallet_balances(self.vendor, self.business)
        return balances["available"], balances["reserved"], balances["withdrawn"]

    def request(self):
        return request_withdrawal(self.vendor, self.business, "100000", self.method)

    def test_open_request_is_reserved_not_withdrawn(self):
        self.request()
        self.assertEqual(
            self.figures(), (Decimal(100000), Decimal(100000), Decimal(0))
        )

    def test_approved_request_is_still_reserved(self):
        withdrawal = self.request()
        approve_withdrawal(withdrawal.pk, self.admin)
        self.assertEqual(
            self.figures(), (Decimal(100000), Decimal(100000), Decimal(0))
        )

    def test_paid_moves_from_reserved_to_withdrawn(self):
        withdrawal = self.request()
        approve_withdrawal(withdrawal.pk, self.admin)
        mark_withdrawal_paid(withdrawal.pk, self.admin, "TXN-1")
        self.assertEqual(
            self.figures(), (Decimal(100000), Decimal(0), Decimal(100000))
        )

    def test_rejected_counts_in_neither(self):
        withdrawal = self.request()
        reject_withdrawal(withdrawal.pk, self.admin, "Wrong account")
        self.assertEqual(
            self.figures(), (Decimal(200000), Decimal(0), Decimal(0))
        )

    def test_unlinked_withdrawal_rows_count_as_withdrawn(self):
        WalletEntry.objects.create(
            vendor=self.vendor,
            business=self.business,
            entry_type=WalletEntry.Type.WITHDRAWAL,
            status=WalletEntry.Status.AVAILABLE,
            net_amount=Decimal(-30000),
        )
        self.assertEqual(
            self.figures(), (Decimal(170000), Decimal(0), Decimal(30000))
        )

    def test_wallet_endpoint_returns_reserved(self):
        self.request()
        self.client.force_authenticate(self.vendor)
        response = self.client.get(reverse("vendor-wallet"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(response.data["reserved"]), Decimal(100000))
        self.assertEqual(Decimal(response.data["withdrawn"]), Decimal(0))
        self.assertEqual(Decimal(response.data["available"]), Decimal(100000))
