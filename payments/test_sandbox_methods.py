from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIRequestFactory, force_authenticate

from orders.models import Order, VendorOrder, VendorOrderStatusEvent

from . import tests as pt
from .methods import PAYMENT_METHODS
from .models import Payment
from .views import SandboxPaymentSimulationView

METHODS = ("airtel_money", "mtn_momo", "card")


@override_settings(PAYMENT_AVAILABLE_METHODS=METHODS)
class SandboxAllMethodsTests(pt.SandboxCase):
    """Airtel Money, MTN Mobile Money and card, each run through the sandbox."""

    def new_payment(self, method):
        order = pt.make_order(self.customer, self.product, 1)
        response = self.api_start(self.customer, order_id=order.pk, method=method)
        self.assertEqual(response.status_code, 201)
        return order, Payment.objects.get(order=order)

    def simulate(self, payment, result):
        request = APIRequestFactory().post(
            "/sandbox/simulate/",
            {"reference": payment.gateway_reference, "result": result},
            format="json",
        )
        force_authenticate(request, user=self.customer)
        return SandboxPaymentSimulationView.as_view()(request)

    def test_methods_list_shows_all_three_available(self):
        response = self.api_client(self.customer).get(reverse("payment-methods"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [(m["code"], m["available"]) for m in response.data["methods"]],
            [(code, True) for code in METHODS],
        )

    def test_start_creates_a_pending_sandbox_payment_for_each_method(self):
        for method in METHODS:
            with self.subTest(method=method):
                order, payment = self.new_payment(method)
                self.assertEqual(payment.method, method)
                self.assertEqual(payment.status, Payment.Status.PENDING)
                self.assertTrue(
                    payment.payment_url.startswith("http://frontend.test/sandbox-pay?")
                )
                self.assertIn(payment.gateway_reference, payment.payment_url)
                self.assertIn(f"order_id={order.pk}", payment.payment_url)
                self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)

    def test_successful_simulation_pays_everything(self):
        for method in METHODS:
            with self.subTest(method=method):
                order, payment = self.new_payment(method)
                stock_before = self.stock_now()

                response = self.simulate(payment, "success")

                self.assertEqual(response.status_code, 200)
                self.reload(payment)
                order.refresh_from_db()
                self.assertEqual(payment.status, Payment.Status.PAID)
                self.assertIsNotNone(payment.paid_at)
                self.assertEqual(order.status, Order.Status.PAID)

                vendor_orders = order.vendor_orders.all()
                self.assertTrue(vendor_orders.exists())
                self.assertFalse(
                    vendor_orders.exclude(status=VendorOrder.Status.PAID).exists()
                )
                events = VendorOrderStatusEvent.objects.filter(
                    vendor_order__in=vendor_orders, to_status=VendorOrder.Status.PAID
                )
                self.assertEqual(events.count(), vendor_orders.count())
                # Stock was taken at checkout and stays taken once paid.
                self.assertEqual(self.stock_now(), stock_before)

    def test_failed_simulation_does_not_pay_the_order(self):
        for method in METHODS:
            with self.subTest(method=method):
                order, payment = self.new_payment(method)
                stock_before = self.stock_now()

                response = self.simulate(payment, "failed")

                self.assertEqual(response.status_code, 200)
                self.reload(payment)
                order.refresh_from_db()
                self.assertEqual(payment.status, Payment.Status.FAILED)
                self.assertIsNone(payment.paid_at)
                self.assertEqual(order.status, Order.Status.CANCELLED)

                vendor_orders = order.vendor_orders.all()
                self.assertFalse(
                    vendor_orders.filter(status=VendorOrder.Status.PAID).exists()
                )
                self.assertFalse(
                    VendorOrderStatusEvent.objects.filter(
                        vendor_order__in=vendor_orders,
                        to_status=VendorOrder.Status.PAID,
                    ).exists()
                )
                # The one unit this order reserved goes back on the shelf.
                self.assertEqual(self.stock_now(), stock_before + 1)

    def test_receipt_after_a_successful_simulation(self):
        for method in METHODS:
            with self.subTest(method=method):
                order, payment = self.new_payment(method)
                self.simulate(payment, "success")

                response = self.api_client(self.customer).get(
                    reverse("payment-status", args=[order.pk])
                )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["status"], "PAID")
                self.assertEqual(response.data["order_status"], "PAID")
                self.assertEqual(response.data["method"], method)
                self.assertEqual(
                    response.data["gateway_reference"], payment.gateway_reference
                )
                self.assertTrue(response.data["gateway_transaction_id"].startswith("SBX-"))
                self.assertIsNotNone(response.data["paid_at"])
                self.assertTrue(response.data["confirmation_code"].startswith("SIM-"))
                self.assertEqual(
                    response.data["payment_channel"], PAYMENT_METHODS[method]
                )

    def orders_listed(self, user):
        response = self.api_client(user).get(reverse("customer-order-list"))
        self.assertEqual(response.status_code, 200)
        data = response.data
        return data["results"] if isinstance(data, dict) else data

    def test_history_and_tracking_after_a_successful_simulation(self):
        for method in METHODS:
            with self.subTest(method=method):
                order, payment = self.new_payment(method)
                self.simulate(payment, "success")

                listed = {item["id"]: item for item in self.orders_listed(self.customer)}
                self.assertEqual(listed[order.pk]["status"], "PAID")

                response = self.api_client(self.customer).get(
                    reverse("customer-order-detail", args=[order.pk])
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["status"], "PAID")
                vendor_orders = response.data["vendor_orders"]
                self.assertTrue(vendor_orders)
                for vendor_order in vendor_orders:
                    self.assertEqual(vendor_order["status"], "PAID")
                    history = [event["status"] for event in vendor_order["status_history"]]
                    self.assertIn("PAID", history)

    def test_history_and_tracking_after_a_failed_simulation(self):
        for method in METHODS:
            with self.subTest(method=method):
                order, payment = self.new_payment(method)
                self.simulate(payment, "failed")

                listed = {item["id"]: item for item in self.orders_listed(self.customer)}
                self.assertEqual(listed[order.pk]["status"], "CANCELLED")

                response = self.api_client(self.customer).get(
                    reverse("customer-order-detail", args=[order.pk])
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["status"], "CANCELLED")
                for vendor_order in response.data["vendor_orders"]:
                    self.assertNotEqual(vendor_order["status"], "PAID")
                    history = [event["status"] for event in vendor_order["status_history"]]
                    self.assertNotIn("PAID", history)

    def test_another_customer_cannot_track_the_order(self):
        order, payment = self.new_payment("card")
        self.simulate(payment, "success")
        other = pt.make_user("other@test.com", pt.User.Role.CUSTOMER)

        response = self.api_client(other).get(
            reverse("customer-order-detail", args=[order.pk])
        )

        self.assertEqual(response.status_code, 404)
        self.assertNotIn(order.pk, [item["id"] for item in self.orders_listed(other)])

    def test_the_frontend_cannot_mark_an_order_paid(self):
        order, _payment = self.new_payment("mtn_momo")
        response = self.api_client(self.customer).patch(
            reverse("customer-order-detail", args=[order.pk]),
            {"status": "PAID"},
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING_PAYMENT)
