from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from cart.models import Cart, CartItem
from cart.tests.helpers import make_business, make_category, make_product, make_user
from orders.models import VendorOrder
from orders.services import change_status, checkout, mark_paid

from .models import WalletEntry, WalletSettings
from .services import release_due_earnings

SHIPPING = {
    "shipping_name": "Jane Doe",
    "shipping_phone": "+256700123456",
    "shipping_address": "Plot 1 Main St",
    "shipping_city_district": "Kampala",
    "notes": "",
}

S = VendorOrder.Status


class ReleaseEarningsTests(TestCase):
    def setUp(self):
        customer = make_user("release_buyer", User.Role.CUSTOMER)
        self.vendor = make_user("release_seller", User.Role.VENDOR)
        business = make_business(self.vendor, name="Release Paws")
        product = make_product(
            business, make_category(), name="Chew toy", price="10.00", stock=5
        )
        cart = Cart.objects.create(customer=customer)
        CartItem.objects.create(cart=cart, product=product, quantity=2)
        order = checkout(customer, SHIPPING)
        mark_paid(order.pk)
        self.vendor_order = order.vendor_orders.get()

    def entry(self):
        return WalletEntry.objects.get()

    def advance(self, *statuses):
        for status in statuses:
            change_status(self.vendor_order.pk, status, self.vendor)

    def deliver(self):
        self.advance(S.PROCESSING, S.SHIPPED, S.DELIVERED)

    def set_hold(self, days):
        row = WalletSettings.load()
        row.hold_days = days
        row.save()

    def run_command(self):
        out = StringIO()
        call_command("release_wallet_earnings", stdout=out)
        return out.getvalue()

    def test_the_default_hold_is_three_days(self):
        self.assertEqual(WalletSettings.load().hold_days, 3)

    def test_delivery_starts_the_hold_instead_of_releasing(self):
        before = timezone.now()

        self.deliver()

        entry = self.entry()
        self.assertEqual(entry.status, WalletEntry.Status.PENDING)
        self.assertIsNone(entry.available_at)
        self.assertGreaterEqual(entry.release_at, before + timedelta(days=3))
        self.assertLess(entry.release_at, timezone.now() + timedelta(days=3))

    def test_a_zero_day_hold_releases_at_once(self):
        self.set_hold(0)

        self.deliver()

        entry = self.entry()
        self.assertEqual(entry.status, WalletEntry.Status.AVAILABLE)
        self.assertIsNotNone(entry.available_at)

    def test_nothing_is_released_before_the_hold_ends(self):
        self.deliver()

        output = self.run_command()

        self.assertIn("Released 0", output)
        self.assertEqual(self.entry().status, WalletEntry.Status.PENDING)

    def test_the_command_releases_once_the_hold_has_ended(self):
        self.deliver()
        WalletEntry.objects.update(release_at=timezone.now() - timedelta(hours=1))

        output = self.run_command()

        self.assertIn("Released 1", output)
        entry = self.entry()
        self.assertEqual(entry.status, WalletEntry.Status.AVAILABLE)
        self.assertIsNotNone(entry.available_at)

    def test_running_it_twice_releases_once(self):
        self.deliver()
        WalletEntry.objects.update(release_at=timezone.now() - timedelta(hours=1))

        self.assertEqual(release_due_earnings(), 1)
        self.assertEqual(release_due_earnings(), 0)

    def test_changing_the_hold_later_keeps_existing_release_dates(self):
        self.deliver()
        original = self.entry().release_at

        self.set_hold(10)

        self.assertEqual(self.entry().release_at, original)

    def test_an_undelivered_earning_is_never_released(self):
        self.assertIsNone(self.entry().release_at)

        self.assertEqual(release_due_earnings(), 0)
        self.assertEqual(self.entry().status, WalletEntry.Status.PENDING)
