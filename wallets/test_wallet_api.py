from decimal import Decimal

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from businesses.models import Business

from .models import WalletEntry
from .services import wallet_balances

T = WalletEntry.Type
S = WalletEntry.Status


def make_user(username, role):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="TestPassword123!",
        role=role,
    )


def make_business(vendor, name, number):
    return Business.objects.create(
        vendor=vendor,
        name=name,
        description="Wallet balance tests",
        contact=f"+2567000000{number}",
        email=f"wallet_api_{number}@example.com",
        address="Kampala",
        city_district="Central",
    )


class WalletDataMixin:
    """One vendor with two businesses, a ledger, and another vendor's money."""

    @staticmethod
    def add(business, entry_type, net, status=S.AVAILABLE, commission="0.00"):
        net, commission = Decimal(net), Decimal(commission)
        gross = net + commission if entry_type == T.EARNING else Decimal("0.00")
        return WalletEntry.objects.create(
            vendor=business.vendor,
            business=business,
            entry_type=entry_type,
            status=status,
            gross_amount=gross,
            commission_amount=commission,
            net_amount=net,
        )

    @classmethod
    def setUpTestData(cls):
        cls.vendor = make_user("wallet_api_vendor", User.Role.VENDOR)
        cls.other_vendor = make_user("wallet_api_other", User.Role.VENDOR)
        cls.customer = make_user("wallet_api_customer", User.Role.CUSTOMER)
        cls.business = make_business(cls.vendor, "Wallet Api One", 31)
        cls.second_business = make_business(cls.vendor, "Wallet Api Two", 32)
        cls.other_business = make_business(cls.other_vendor, "Wallet Api Other", 33)

        cls.add(cls.business, T.EARNING, "1000.00", status=S.PENDING)
        cls.add(cls.business, T.EARNING, "4000.00", commission="1000.00")
        cls.add(cls.business, T.EARNING, "3000.00", status=S.VOIDED)
        cls.add(cls.business, T.REFUND_DEDUCTION, "-500.00")
        cls.add(cls.business, T.WITHDRAWAL, "-2000.00")
        cls.add(cls.second_business, T.EARNING, "2500.00")
        cls.add(cls.other_business, T.EARNING, "9999.00")


class WalletBalanceTests(WalletDataMixin, TestCase):
    def test_a_vendor_with_no_entries_has_zero_everywhere(self):
        newcomer = make_user("wallet_api_new", User.Role.VENDOR)

        balances = wallet_balances(newcomer)

        for value in balances.values():
            self.assertEqual(value, Decimal("0.00"))

    def test_combined_wallet_adds_up_every_business(self):
        balances = wallet_balances(self.vendor)

        self.assertEqual(balances["pending"], Decimal("1000.00"))
        self.assertEqual(balances["available"], Decimal("4000.00"))
        self.assertEqual(balances["total_earned"], Decimal("7500.00"))
        self.assertEqual(balances["gross_sales"], Decimal("8500.00"))
        self.assertEqual(balances["commission_paid"], Decimal("1000.00"))
        self.assertEqual(balances["withdrawn"], Decimal("2000.00"))

    def test_one_business_wallet_only_counts_that_business(self):
        first = wallet_balances(self.vendor, self.business)
        second = wallet_balances(self.vendor, self.second_business)

        self.assertEqual(first["available"], Decimal("1500.00"))
        self.assertEqual(first["total_earned"], Decimal("5000.00"))
        self.assertEqual(second["available"], Decimal("2500.00"))
        self.assertEqual(second["pending"], Decimal("0.00"))

    def test_voided_earnings_never_count(self):
        balances = wallet_balances(self.vendor, self.business)

        self.assertEqual(balances["gross_sales"], Decimal("6000.00"))

    def test_another_vendors_money_is_not_counted(self):
        balances = wallet_balances(self.other_vendor)

        self.assertEqual(balances["available"], Decimal("9999.00"))


class WalletApiTests(WalletDataMixin, APITestCase):
    def get(self, name, user=None, **params):
        if user is not None:
            self.client.force_authenticate(user=user)
        return self.client.get(reverse(name), params)

    def test_the_wallet_needs_a_vendor(self):
        self.assertEqual(self.get("vendor-wallet").status_code, 401)
        self.assertEqual(self.get("vendor-wallet", self.customer).status_code, 403)
        self.assertEqual(
            self.get("vendor-wallet-transactions", self.customer).status_code, 403
        )

    def test_summary_combines_all_businesses(self):
        response = self.get("vendor-wallet", self.vendor)

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["business"])
        self.assertEqual(response.data["currency"], settings.PAYMENT_CURRENCY)
        self.assertEqual(Decimal(response.data["pending"]), Decimal("1000.00"))
        self.assertEqual(Decimal(response.data["available"]), Decimal("4000.00"))
        self.assertEqual(Decimal(response.data["withdrawn"]), Decimal("2000.00"))

    def test_summary_can_filter_to_one_business(self):
        response = self.get("vendor-wallet", self.vendor, business=str(self.business.pk))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(str(response.data["business"]), str(self.business.pk))
        self.assertEqual(Decimal(response.data["available"]), Decimal("1500.00"))

    def test_summary_refuses_another_vendors_business(self):
        response = self.get(
            "vendor-wallet", self.vendor, business=str(self.other_business.pk)
        )

        self.assertEqual(response.status_code, 404)

    def test_summary_rejects_a_bad_business_id(self):
        response = self.get("vendor-wallet", self.vendor, business="nope")

        self.assertEqual(response.status_code, 400)

    def test_history_lists_only_my_entries(self):
        response = self.get("vendor-wallet-transactions", self.vendor)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 6)
        self.assertNotIn(
            str(self.other_business.pk),
            {str(row["business"]) for row in response.data["results"]},
        )

    def test_history_filters_by_business_and_type(self):
        by_business = self.get(
            "vendor-wallet-transactions",
            self.vendor,
            business=str(self.second_business.pk),
        )
        by_type = self.get(
            "vendor-wallet-transactions", self.vendor, entry_type="WITHDRAWAL"
        )

        self.assertEqual(by_business.data["count"], 1)
        self.assertEqual(by_type.data["count"], 1)
        self.assertEqual(
            Decimal(by_type.data["results"][0]["net_amount"]), Decimal("-2000.00")
        )
