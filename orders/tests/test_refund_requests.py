from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from cart.tests.helpers import make_user
from orders.models import (
    OrderItem,
    RefundRequest,
    RefundSettings,
    VendorOrder,
    VendorOrderStatusEvent,
)
from orders.services import change_status
from orders.tests.test_pet_checkout import make_pet
from orders.tests.test_vendor_orders import VendorOrderTestCase
from wallets.models import WalletEntry

URL = "/api/orders/refund-requests/"


class RefundRequestTests(VendorOrderTestCase):
    def setUp(self):
        super().setUp()
        self.other_customer = make_user("buyer2", User.Role.CUSTOMER)
        self.client = self.client_for(self.customer)

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def delivered_vendor_order(self):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)
        for new_status in (
            VendorOrder.Status.PROCESSING,
            VendorOrder.Status.SHIPPED,
            VendorOrder.Status.DELIVERED,
        ):
            change_status(vendor_order.pk, new_status, self.vendor_one)
        vendor_order.refresh_from_db()
        return vendor_order

    def backdate_delivery(self, vendor_order, days):
        VendorOrderStatusEvent.objects.filter(
            vendor_order=vendor_order, to_status=VendorOrder.Status.DELIVERED
        ).update(created_at=timezone.now() - timedelta(days=days))

    def add_pet(self, vendor_order):
        pet = make_pet(self.vendor_one, self.business_one)
        OrderItem.objects.create(
            vendor_order=vendor_order,
            pet=pet,
            quantity=1,
            unit_price=Decimal("500000.00"),
        )

    def ask(self, vendor_order, client=None, **extra):
        payload = {
            "vendor_order": vendor_order.pk,
            "reason": "DAMAGED",
            "description": "Arrived broken",
        }
        payload.update(extra)
        return (client or self.client).post(URL, payload, format="json")

    def test_a_delivered_order_can_be_refunded_in_full_by_default(self):
        vendor_order = self.delivered_vendor_order()
        wallet_entries = WalletEntry.objects.count()

        response = self.ask(vendor_order)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "REQUESTED")
        self.assertEqual(Decimal(response.data["amount"]), Decimal("20.00"))
        self.assertEqual(response.data["business_name"], "Paws Place")
        self.assertEqual(RefundRequest.objects.count(), 1)
        self.assertEqual(WalletEntry.objects.count(), wallet_entries)

    def test_a_partial_amount_is_accepted(self):
        vendor_order = self.delivered_vendor_order()

        response = self.ask(vendor_order, amount="5.00")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Decimal(response.data["amount"]), Decimal("5.00"))

    def test_an_order_that_is_not_delivered_is_refused(self):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)

        response = self.ask(vendor_order)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_a_request_after_the_window_is_refused(self):
        vendor_order = self.delivered_vendor_order()
        self.backdate_delivery(vendor_order, days=10)

        response = self.ask(vendor_order)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_a_longer_window_allows_an_older_delivery(self):
        vendor_order = self.delivered_vendor_order()
        self.backdate_delivery(vendor_order, days=10)
        settings_row = RefundSettings.load()
        settings_row.return_window_days = 30
        settings_row.save()

        response = self.ask(vendor_order)

        self.assertEqual(response.status_code, 201, response.data)

    def test_a_window_of_zero_turns_requests_off(self):
        vendor_order = self.delivered_vendor_order()
        settings_row = RefundSettings.load()
        settings_row.return_window_days = 0
        settings_row.save()

        response = self.ask(vendor_order)

        self.assertEqual(response.status_code, 400)

    def test_an_order_with_a_pet_is_refused_by_default(self):
        vendor_order = self.delivered_vendor_order()
        self.add_pet(vendor_order)

        response = self.ask(vendor_order)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_an_order_with_a_pet_is_allowed_when_the_setting_is_on(self):
        vendor_order = self.delivered_vendor_order()
        self.add_pet(vendor_order)
        settings_row = RefundSettings.load()
        settings_row.allow_pet_refunds = True
        settings_row.save()

        response = self.ask(vendor_order, amount="20.00")

        self.assertEqual(response.status_code, 201, response.data)

    def test_a_second_open_request_is_refused(self):
        vendor_order = self.delivered_vendor_order()
        self.assertEqual(self.ask(vendor_order).status_code, 201)

        response = self.ask(vendor_order)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(RefundRequest.objects.count(), 1)

    def test_a_new_request_is_allowed_after_the_first_is_rejected(self):
        vendor_order = self.delivered_vendor_order()
        self.ask(vendor_order)
        RefundRequest.objects.update(status=RefundRequest.Status.REJECTED)

        response = self.ask(vendor_order)

        self.assertEqual(response.status_code, 201, response.data)

    def test_an_amount_above_the_order_total_is_refused(self):
        vendor_order = self.delivered_vendor_order()

        response = self.ask(vendor_order, amount="20.01")

        self.assertEqual(response.status_code, 400)

    def test_money_already_refunded_is_taken_off_what_can_be_asked(self):
        vendor_order = self.delivered_vendor_order()
        RefundRequest.objects.create(
            vendor_order=vendor_order,
            customer=self.customer,
            reason=RefundRequest.Reason.DAMAGED,
            description="Earlier refund",
            amount=Decimal("5.00"),
            status=RefundRequest.Status.PROCESSED,
        )

        too_much = self.ask(vendor_order, amount="16.00")
        enough = self.ask(vendor_order, amount="15.00")

        self.assertEqual(too_much.status_code, 400)
        self.assertEqual(enough.status_code, 201, enough.data)

    def test_a_bad_reason_or_missing_description_is_refused(self):
        vendor_order = self.delivered_vendor_order()

        bad_reason = self.ask(vendor_order, reason="BORED")
        no_description = self.client.post(
            URL,
            {"vendor_order": vendor_order.pk, "reason": "DAMAGED"},
            format="json",
        )

        self.assertEqual(bad_reason.status_code, 400)
        self.assertEqual(no_description.status_code, 400)

    def test_another_customers_order_is_not_found(self):
        vendor_order = self.delivered_vendor_order()

        response = self.ask(vendor_order, client=self.client_for(self.other_customer))

        self.assertEqual(response.status_code, 404)
        self.assertEqual(RefundRequest.objects.count(), 0)

    def test_a_vendor_cannot_use_the_customer_endpoint(self):
        vendor_order = self.delivered_vendor_order()

        response = self.ask(vendor_order, client=self.client_for(self.vendor_one))

        self.assertEqual(response.status_code, 403)

    def test_an_anonymous_user_is_refused(self):
        vendor_order = self.delivered_vendor_order()

        response = self.ask(vendor_order, client=APIClient())

        self.assertIn(response.status_code, (401, 403))

    def test_the_list_and_detail_show_only_my_requests(self):
        vendor_order = self.delivered_vendor_order()
        created = self.ask(vendor_order)
        refund_id = created.data["id"]

        mine = self.client.get(URL)
        detail = self.client.get(f"{URL}{refund_id}/")
        other = self.client_for(self.other_customer)

        self.assertEqual(mine.status_code, 200)
        self.assertEqual(len(mine.data), 1)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["id"], refund_id)
        self.assertEqual(len(other.get(URL).data), 0)
        self.assertEqual(other.get(f"{URL}{refund_id}/").status_code, 404)
