from decimal import Decimal

from rest_framework.test import APIClient

from orders.models import RefundRequest
from orders.tests.test_vendor_orders import VendorOrderTestCase

URL = "/api/orders/refund-requests/"


class CustomerRefundRejectionReasonTests(VendorOrderTestCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        self.client.force_authenticate(self.customer)

    def make_request(self, status, rejection_reason=""):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)
        return RefundRequest.objects.create(
            vendor_order=vendor_order,
            customer=self.customer,
            reason=RefundRequest.Reason.DAMAGED,
            description="Arrived broken",
            amount=Decimal("20.00"),
            status=status,
            rejection_reason=rejection_reason,
        )

    def test_the_detail_shows_why_a_request_was_rejected(self):
        refund = self.make_request(
            RefundRequest.Status.REJECTED, "Outside our policy"
        )

        response = self.client.get(f"{URL}{refund.pk}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "REJECTED")
        self.assertEqual(response.data["rejection_reason"], "Outside our policy")

    def test_the_list_shows_the_reason_too(self):
        self.make_request(RefundRequest.Status.REJECTED, "Outside our policy")

        response = self.client.get(URL)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["rejection_reason"], "Outside our policy")

    def test_a_request_that_was_not_rejected_has_an_empty_reason(self):
        refund = self.make_request(RefundRequest.Status.REQUESTED)

        response = self.client.get(f"{URL}{refund.pk}/")

        self.assertEqual(response.data["rejection_reason"], "")
