from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from audit.models import AuditLog
from cart.models import Cart, CartItem
from cart.tests.helpers import make_business, make_category, make_product, make_user
from orders.models import VendorOrder, VendorOrderStatusEvent
from orders.services import change_status, checkout, mark_paid

from .models import WalletEntry, WalletSettings
from .services import backfill_earnings

SHIPPING = {
    "shipping_name": "Jane Doe",
    "shipping_phone": "+256700123456",
    "shipping_address": "Plot 1 Main St",
    "shipping_city_district": "Kampala",
    "notes": "",
}

S = VendorOrder.Status


class BackfillTests(TestCase):
    def setUp(self):
        self.customer = make_user("backfill_buyer", User.Role.CUSTOMER)
        self.vendor = make_user("backfill_seller", User.Role.VENDOR)
        self.business = make_business(self.vendor, name="Backfill Paws")
        self.product = make_product(
            self.business, make_category(), name="Chew toy", price="10.00", stock=50
        )

    def placed_order(self, quantity=2):
        cart, _ = Cart.objects.get_or_create(customer=self.customer)
        CartItem.objects.create(cart=cart, product=self.product, quantity=quantity)
        return checkout(self.customer, SHIPPING)

    def paid_vendor_order(self):
        """A paid order, with its wallet rows removed as if it predated the wallet."""
        order = self.placed_order()
        mark_paid(order.pk)
        WalletEntry.objects.all().delete()
        return order.vendor_orders.get()

    def deliver(self, vendor_order, days_ago):
        for status in (S.PROCESSING, S.SHIPPED, S.DELIVERED):
            change_status(vendor_order.pk, status, self.vendor)
        WalletEntry.objects.all().delete()
        VendorOrderStatusEvent.objects.filter(to_status=S.DELIVERED).update(
            created_at=timezone.now() - timedelta(days=days_ago)
        )

    def test_a_paid_undelivered_order_becomes_a_pending_earning(self):
        vendor_order = self.paid_vendor_order()

        result = backfill_earnings()

        entry = WalletEntry.objects.get()
        self.assertEqual(result["credited"], 1)
        self.assertEqual(entry.vendor_order, vendor_order)
        self.assertEqual(entry.vendor, self.vendor)
        self.assertEqual(entry.status, WalletEntry.Status.PENDING)
        self.assertIsNone(entry.release_at)
        self.assertEqual(entry.gross_amount, Decimal("20.00"))
        self.assertEqual(entry.net_amount, Decimal("20.00"))
        self.assertIn("backfilled", entry.description)

    def test_an_order_delivered_long_ago_is_available(self):
        vendor_order = self.paid_vendor_order()
        self.deliver(vendor_order, days_ago=10)

        result = backfill_earnings()

        entry = WalletEntry.objects.get()
        self.assertEqual(result["available"], 1)
        self.assertEqual(entry.status, WalletEntry.Status.AVAILABLE)
        self.assertEqual(entry.available_at, entry.release_at)
        self.assertLess(entry.release_at, timezone.now())

    def test_a_recently_delivered_order_waits_out_the_hold(self):
        vendor_order = self.paid_vendor_order()
        self.deliver(vendor_order, days_ago=1)

        result = backfill_earnings()

        entry = WalletEntry.objects.get()
        self.assertEqual(result["pending"], 1)
        self.assertEqual(entry.status, WalletEntry.Status.PENDING)
        self.assertGreater(entry.release_at, timezone.now())

    def test_refunds_are_not_credited(self):
        for refund in (
            VendorOrder.RefundStatus.REQUIRED,
            VendorOrder.RefundStatus.REFUNDED,
        ):
            vendor_order = self.paid_vendor_order()
            VendorOrder.objects.filter(pk=vendor_order.pk).update(refund_status=refund)

        self.assertEqual(backfill_earnings()["credited"], 0)
        self.assertEqual(WalletEntry.objects.count(), 0)

    def test_cancelled_orders_are_not_credited(self):
        vendor_order = self.paid_vendor_order()
        change_status(vendor_order.pk, S.CANCELLED, self.vendor)
        WalletEntry.objects.all().delete()

        self.assertEqual(backfill_earnings()["credited"], 0)

    def test_unpaid_orders_are_not_credited(self):
        self.placed_order()

        self.assertEqual(backfill_earnings()["credited"], 0)

    def test_orders_that_already_have_an_earning_are_skipped(self):
        order = self.placed_order()
        mark_paid(order.pk)

        self.assertEqual(backfill_earnings()["credited"], 0)
        self.assertEqual(WalletEntry.objects.count(), 1)

    def test_a_dry_run_writes_nothing(self):
        self.paid_vendor_order()

        result = backfill_earnings(dry_run=True)

        self.assertEqual(result["credited"], 1)
        self.assertEqual(result["net"], Decimal("20.00"))
        self.assertEqual(WalletEntry.objects.count(), 0)
        self.assertFalse(AuditLog.objects.filter(action="wallet.backfill").exists())

    def test_running_twice_credits_once(self):
        self.paid_vendor_order()

        first = backfill_earnings()
        second = backfill_earnings()

        self.assertEqual(first["credited"], 1)
        self.assertEqual(second["credited"], 0)
        self.assertEqual(WalletEntry.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(action="wallet.backfill").count(), 1)

    def test_the_current_commission_rate_is_used_and_kept(self):
        WalletSettings(commission_percent=Decimal("10.00")).save()
        self.paid_vendor_order()

        backfill_earnings()

        entry = WalletEntry.objects.get()
        self.assertEqual(entry.commission_rate, Decimal("10.00"))
        self.assertEqual(entry.commission_amount, Decimal("2.00"))
        self.assertEqual(entry.net_amount, Decimal("18.00"))

    def test_a_real_run_writes_one_audit_entry_with_the_totals(self):
        self.paid_vendor_order()

        backfill_earnings()

        audit = AuditLog.objects.get(action="wallet.backfill")
        self.assertEqual(audit.details["credited"], 1)
        self.assertEqual(audit.details["net"], "20.00")

    def test_the_command_reports_dry_runs_and_real_runs(self):
        self.paid_vendor_order()

        dry = StringIO()
        call_command("backfill_wallet_earnings", "--dry-run", stdout=dry)
        self.assertIn("DRY RUN: would credit 1", dry.getvalue())
        self.assertEqual(WalletEntry.objects.count(), 0)

        real = StringIO()
        call_command("backfill_wallet_earnings", stdout=real)
        self.assertIn("Credited 1", real.getvalue())
        self.assertEqual(WalletEntry.objects.count(), 1)
