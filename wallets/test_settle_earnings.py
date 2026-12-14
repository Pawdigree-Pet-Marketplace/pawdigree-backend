from django.test import TestCase

from accounts.models import User
from cart.models import Cart, CartItem
from cart.tests.helpers import make_business, make_category, make_product, make_user
from orders.models import VendorOrder
from orders.services import change_status, checkout, mark_paid

from .models import WalletEntry, WalletSettings

SHIPPING = {
    "shipping_name": "Jane Doe",
    "shipping_phone": "+256700123456",
    "shipping_address": "Plot 1 Main St",
    "shipping_city_district": "Kampala",
    "notes": "",
}

S = VendorOrder.Status


class SettleEarningsTests(TestCase):
    def setUp(self):
        self.customer = make_user("settle_buyer", User.Role.CUSTOMER)
        self.vendor_one = make_user("settle_seller1", User.Role.VENDOR)
        self.vendor_two = make_user("settle_seller2", User.Role.VENDOR)
        self.business_one = make_business(self.vendor_one, name="Settle Paws")
        self.business_two = make_business(self.vendor_two, name="Settle Fur")
        category = make_category()
        toy = make_product(
            self.business_one, category, name="Chew toy", price="10.00", stock=5
        )
        bed = make_product(
            self.business_two, category, name="Dog bed", price="25.50", stock=3
        )
        cart = Cart.objects.create(customer=self.customer)
        CartItem.objects.create(cart=cart, product=toy, quantity=2)
        CartItem.objects.create(cart=cart, product=bed, quantity=1)
        self.order = checkout(self.customer, SHIPPING)
        mark_paid(self.order.pk)
        self.first_order = self.order.vendor_orders.get(business=self.business_one)

    def entry(self, business):
        return WalletEntry.objects.get(business=business)

    def advance(self, *statuses):
        for status in statuses:
            change_status(self.first_order.pk, status, self.vendor_one)

    def test_earning_stays_pending_until_delivery(self):
        self.advance(S.PROCESSING, S.SHIPPED)

        self.assertEqual(
            self.entry(self.business_one).status, WalletEntry.Status.PENDING
        )

    def test_delivery_with_no_hold_makes_that_earning_available(self):
        settings_row = WalletSettings.load()
        settings_row.hold_days = 0
        settings_row.save()
        self.advance(S.PROCESSING, S.SHIPPED, S.DELIVERED)

        delivered = self.entry(self.business_one)
        self.assertEqual(delivered.status, WalletEntry.Status.AVAILABLE)
        self.assertIsNotNone(delivered.available_at)
        self.assertEqual(
            self.entry(self.business_two).status, WalletEntry.Status.PENDING
        )

    def test_cancelling_a_paid_order_voids_that_earning(self):
        self.advance(S.CANCELLED)

        self.assertEqual(
            self.entry(self.business_one).status, WalletEntry.Status.VOIDED
        )
        self.assertEqual(
            self.entry(self.business_two).status, WalletEntry.Status.PENDING
        )
