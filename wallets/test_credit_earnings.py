from decimal import Decimal

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from accounts.models import User
from cart.models import Cart, CartItem
from cart.tests.helpers import make_business, make_category, make_product, make_user
from orders.services import cancel_unpaid_order, checkout, mark_paid

from .models import WalletEntry, WalletSettings

SHIPPING = {
    "shipping_name": "Jane Doe",
    "shipping_phone": "+256700123456",
    "shipping_address": "Plot 1 Main St",
    "shipping_city_district": "Kampala",
    "notes": "",
}


class CreditEarningsTests(TestCase):
    def setUp(self):
        self.customer = make_user("wallet_buyer", User.Role.CUSTOMER)
        self.vendor_one = make_user("wallet_seller1", User.Role.VENDOR)
        self.vendor_two = make_user("wallet_seller2", User.Role.VENDOR)
        self.business_one = make_business(self.vendor_one, name="Wallet Paws")
        self.business_two = make_business(self.vendor_two, name="Wallet Fur")
        self.category = make_category()
        self.toy = make_product(
            self.business_one, self.category, name="Chew toy", price="10.00", stock=5
        )
        self.bed = make_product(
            self.business_two, self.category, name="Dog bed", price="25.50", stock=3
        )

    def add_to_cart(self, product, quantity):
        cart, _ = Cart.objects.get_or_create(customer=self.customer)
        CartItem.objects.create(cart=cart, product=product, quantity=quantity)

    def make_order(self):
        self.add_to_cart(self.toy, 2)
        self.add_to_cart(self.bed, 1)
        return checkout(self.customer, SHIPPING)

    def entry(self, business):
        return WalletEntry.objects.get(business=business)

    def test_paying_an_order_credits_a_pending_earning_per_vendor_order(self):
        order = self.make_order()

        mark_paid(order.pk)

        self.assertEqual(WalletEntry.objects.count(), 2)
        first = self.entry(self.business_one)
        self.assertEqual(first.vendor, self.vendor_one)
        self.assertEqual(first.entry_type, WalletEntry.Type.EARNING)
        self.assertEqual(first.status, WalletEntry.Status.PENDING)
        self.assertEqual(first.gross_amount, Decimal("20.00"))
        self.assertEqual(first.commission_amount, Decimal("0.00"))
        self.assertEqual(first.net_amount, Decimal("20.00"))
        second = self.entry(self.business_two)
        self.assertEqual(second.vendor, self.vendor_two)
        self.assertEqual(second.gross_amount, Decimal("25.50"))
        self.assertEqual(second.net_amount, Decimal("25.50"))

    def test_paying_the_same_order_twice_credits_once(self):
        order = self.make_order()

        mark_paid(order.pk)
        mark_paid(order.pk)

        self.assertEqual(WalletEntry.objects.count(), 2)

    def test_commission_uses_the_setting_and_keeps_the_rate(self):
        WalletSettings(commission_percent=Decimal("10.00")).save()
        order = self.make_order()

        mark_paid(order.pk)

        first = self.entry(self.business_one)
        self.assertEqual(first.commission_rate, Decimal("10.00"))
        self.assertEqual(first.commission_amount, Decimal("2.00"))
        self.assertEqual(first.net_amount, Decimal("18.00"))
        second = self.entry(self.business_two)
        self.assertEqual(second.commission_amount, Decimal("2.55"))
        self.assertEqual(second.net_amount, Decimal("22.95"))

    def test_an_unpaid_order_has_no_earnings(self):
        self.make_order()

        self.assertEqual(WalletEntry.objects.count(), 0)

    def test_a_cancelled_order_is_not_credited(self):
        order = self.make_order()
        cancel_unpaid_order(order.pk)

        with self.assertRaises(ValidationError):
            mark_paid(order.pk)

        self.assertEqual(WalletEntry.objects.count(), 0)
