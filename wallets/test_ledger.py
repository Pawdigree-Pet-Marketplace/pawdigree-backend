from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.test import TestCase

from accounts.models import User
from businesses.models import Business
from orders.models import Order, VendorOrder

from .models import WalletEntry, WalletSettings


class WalletSettingsTests(TestCase):
    def test_commission_defaults_to_zero(self):
        self.assertEqual(WalletSettings.load().commission_percent, Decimal("0.00"))

    def test_only_one_settings_row_exists(self):
        WalletSettings.load()
        WalletSettings(commission_percent=Decimal("5.00")).save()

        self.assertEqual(WalletSettings.objects.count(), 1)
        self.assertEqual(WalletSettings.load().commission_percent, Decimal("5.00"))


class WalletEntryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user(
            username="wallet_customer",
            email="wallet_customer@example.com",
            password="TestPassword123!",
            role=User.Role.CUSTOMER,
        )
        cls.vendor = User.objects.create_user(
            username="wallet_vendor",
            email="wallet_vendor@example.com",
            password="TestPassword123!",
            role=User.Role.VENDOR,
        )
        cls.business = Business.objects.create(
            vendor=cls.vendor,
            name="Wallet Test Business",
            description="First business for wallet tests",
            contact="+256700000011",
            email="wallet_business@example.com",
            address="Kampala",
            city_district="Central",
        )
        cls.second_business = Business.objects.create(
            vendor=cls.vendor,
            name="Wallet Second Business",
            description="Second business for wallet tests",
            contact="+256700000012",
            email="wallet_business_two@example.com",
            address="Kampala",
            city_district="Central",
        )
        cls.order = Order.objects.create(customer=cls.customer)
        cls.vendor_order = VendorOrder.objects.create(
            order=cls.order, business=cls.business
        )
        cls.second_vendor_order = VendorOrder.objects.create(
            order=cls.order, business=cls.second_business
        )

    def make_earning(self, vendor_order, gross="10000.00", rate="0.00"):
        gross = Decimal(gross)
        commission = (gross * Decimal(rate) / 100).quantize(Decimal("0.01"))
        return WalletEntry.objects.create(
            vendor=self.vendor,
            business=vendor_order.business,
            vendor_order=vendor_order,
            entry_type=WalletEntry.Type.EARNING,
            gross_amount=gross,
            commission_rate=Decimal(rate),
            commission_amount=commission,
            net_amount=gross - commission,
        )

    def test_earning_starts_pending_with_no_commission(self):
        entry = self.make_earning(self.vendor_order)

        self.assertEqual(entry.status, WalletEntry.Status.PENDING)
        self.assertEqual(entry.commission_amount, Decimal("0.00"))
        self.assertEqual(entry.net_amount, Decimal("10000.00"))
        self.assertIsNone(entry.available_at)

    def test_commission_is_split_out_of_gross(self):
        entry = self.make_earning(self.vendor_order, gross="10000.00", rate="5.00")

        self.assertEqual(entry.commission_rate, Decimal("5.00"))
        self.assertEqual(entry.commission_amount, Decimal("500.00"))
        self.assertEqual(entry.net_amount, Decimal("9500.00"))

    def test_one_earning_per_vendor_order(self):
        self.make_earning(self.vendor_order)

        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make_earning(self.vendor_order)

    def test_other_entry_types_can_repeat_for_a_vendor_order(self):
        for amount in ("-2000.00", "-1000.00"):
            WalletEntry.objects.create(
                vendor=self.vendor,
                business=self.business,
                vendor_order=self.vendor_order,
                entry_type=WalletEntry.Type.REFUND_DEDUCTION,
                status=WalletEntry.Status.AVAILABLE,
                net_amount=Decimal(amount),
            )

        self.assertEqual(self.vendor_order.wallet_entries.count(), 2)

    def test_earning_net_must_equal_gross_minus_commission(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            WalletEntry.objects.create(
                vendor=self.vendor,
                business=self.business,
                vendor_order=self.vendor_order,
                entry_type=WalletEntry.Type.EARNING,
                gross_amount=Decimal("10000.00"),
                commission_amount=Decimal("0.00"),
                net_amount=Decimal("9000.00"),
            )

    def test_one_ledger_gives_combined_and_per_business_totals(self):
        self.make_earning(self.vendor_order, gross="10000.00")
        self.make_earning(self.second_vendor_order, gross="4000.00")

        def total(**filters):
            return WalletEntry.objects.filter(
                vendor=self.vendor, **filters
            ).aggregate(total=Sum("net_amount"))["total"]

        self.assertEqual(total(), Decimal("14000.00"))
        self.assertEqual(total(business=self.business), Decimal("10000.00"))
        self.assertEqual(total(business=self.second_business), Decimal("4000.00"))
