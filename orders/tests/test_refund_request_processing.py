from decimal import Decimal

from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditLog
from cart.tests.helpers import make_user
from notification.models import Notification
from orders.models import RefundRequest, VendorOrder
from orders.services import change_status
from orders.tests.test_vendor_orders import VendorOrderTestCase
from wallets.models import WalletEntry, WalletSettings
from wallets.services import wallet_balances

ADMIN_URL = "/api/orders/admin/refund-requests/"


class RefundRequestProcessingTests(VendorOrderTestCase):
    def setUp(self):
        super().setUp()
        self.system_admin = make_user("sysadmin_process", User.Role.SYSTEM_ADMIN)
        self.admin_client = self.client_for(self.admin)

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
        return vendor_order

    def make_refund(self, amount="20.00", status=RefundRequest.Status.APPROVED):
        return RefundRequest.objects.create(
            vendor_order=self.delivered_vendor_order(),
            customer=self.customer,
            reason=RefundRequest.Reason.DAMAGED,
            description="Arrived broken",
            amount=Decimal(amount),
            status=status,
        )

    def process(self, refund, reference="RF-1", client=None):
        return (client or self.admin_client).post(
            f"{ADMIN_URL}{refund.pk}/process/",
            {"gateway_reference": reference},
            format="json",
        )

    def deductions(self, refund):
        return WalletEntry.objects.filter(
            refund_request=refund, entry_type=WalletEntry.Type.REFUND_DEDUCTION
        )

    def available(self):
        return wallet_balances(self.vendor_one, self.business_one)["available"]

    def test_processing_records_the_refund_and_reduces_the_wallet(self):
        refund = self.make_refund()
        earning = WalletEntry.objects.get(
            vendor_order=refund.vendor_order, entry_type=WalletEntry.Type.EARNING
        )
        self.assertEqual(earning.gross_amount, Decimal("20.00"))

        response = self.process(refund)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "PROCESSED")
        self.assertEqual(response.data["gateway_reference"], "RF-1")
        self.assertEqual(response.data["processed_by_id"], self.admin.pk)
        refund.refresh_from_db()
        self.assertEqual(refund.status, RefundRequest.Status.PROCESSED)
        self.assertIsNotNone(refund.processed_at)

        entry = self.deductions(refund).get()
        self.assertEqual(entry.net_amount, Decimal("-20.00"))
        self.assertEqual(entry.vendor, self.vendor_one)
        self.assertEqual(entry.business, self.business_one)
        self.assertEqual(entry.vendor_order, refund.vendor_order)
        self.assertEqual(entry.status, WalletEntry.Status.AVAILABLE)
        # The earning is still on hold, so the wallet is now below zero.
        self.assertEqual(self.available(), Decimal("-20.00"))
        self.assertTrue(
            AuditLog.objects.filter(action="refund_request.processed").exists()
        )

    def test_a_partial_refund_takes_only_the_vendors_net_share(self):
        wallet_settings = WalletSettings.load()
        wallet_settings.commission_percent = Decimal("10.00")
        wallet_settings.save()
        refund = self.make_refund(amount="10.00")
        earning = WalletEntry.objects.get(
            vendor_order=refund.vendor_order, entry_type=WalletEntry.Type.EARNING
        )
        self.assertEqual(earning.net_amount, Decimal("18.00"))

        response = self.process(refund)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.deductions(refund).get().net_amount, Decimal("-9.00"))

    def test_only_an_approved_request_can_be_processed(self):
        for status in (
            RefundRequest.Status.REQUESTED,
            RefundRequest.Status.REJECTED,
        ):
            refund = self.make_refund(status=status)
            self.assertEqual(self.process(refund).status_code, 400)
            self.assertEqual(self.deductions(refund).count(), 0)
            refund.refresh_from_db()
            self.assertEqual(refund.status, status)

    def test_processing_twice_takes_the_money_once(self):
        refund = self.make_refund()
        self.assertEqual(self.process(refund).status_code, 200)

        again = self.process(refund, reference="RF-2")

        self.assertEqual(again.status_code, 400)
        self.assertEqual(self.deductions(refund).count(), 1)

    def test_a_reference_is_required(self):
        refund = self.make_refund()
        for body in ({}, {"gateway_reference": ""}, {"gateway_reference": "   "}):
            response = self.admin_client.post(
                f"{ADMIN_URL}{refund.pk}/process/", body, format="json"
            )
            self.assertEqual(response.status_code, 400)
        refund.refresh_from_db()
        self.assertEqual(refund.status, RefundRequest.Status.APPROVED)
        self.assertEqual(self.deductions(refund).count(), 0)

    def test_a_reference_cannot_be_used_twice(self):
        first = self.make_refund()
        second = self.make_refund()
        self.assertEqual(self.process(first, reference="RF-9").status_code, 200)

        response = self.process(second, reference="RF-9")

        self.assertEqual(response.status_code, 400)
        self.assertIn("gateway_reference", response.data)
        second.refresh_from_db()
        self.assertEqual(second.status, RefundRequest.Status.APPROVED)
        self.assertEqual(self.deductions(second).count(), 0)

    def test_an_order_with_no_recorded_earning_is_refused(self):
        refund = self.make_refund()
        WalletEntry.objects.filter(vendor_order=refund.vendor_order).delete()

        response = self.process(refund)

        self.assertEqual(response.status_code, 400)
        refund.refresh_from_db()
        self.assertEqual(refund.status, RefundRequest.Status.APPROVED)
        self.assertEqual(self.deductions(refund).count(), 0)

    def test_the_customer_and_the_vendor_are_notified(self):
        refund = self.make_refund()

        with self.captureOnCommitCallbacks(execute=True):
            response = self.process(refund)

        self.assertEqual(response.status_code, 200)
        kind = Notification.Type.REFUND_REQUEST_PROCESSED
        customer_note = Notification.objects.get(user=self.customer, type=kind)
        self.assertIn("RF-1", customer_note.message)
        vendor_note = Notification.objects.get(user=self.vendor_one, type=kind)
        self.assertEqual(vendor_note.business_id, self.business_one.pk)
        self.assertEqual(vendor_note.reference_id, str(refund.pk))

    def test_admin_and_system_admin_can_process(self):
        for index, user in enumerate((self.admin, self.system_admin)):
            refund = self.make_refund()
            response = self.process(
                refund, reference=f"RF-A{index}", client=self.client_for(user)
            )
            self.assertEqual(response.status_code, 200)

    def test_customers_vendors_and_anonymous_users_are_refused(self):
        refund = self.make_refund()
        for client, expected in (
            (self.client_for(self.customer), 403),
            (self.client_for(self.vendor_one), 403),
            (APIClient(), 401),
        ):
            response = self.process(refund, client=client)
            self.assertEqual(response.status_code, expected)
        refund.refresh_from_db()
        self.assertEqual(refund.status, RefundRequest.Status.APPROVED)

    def test_unknown_request_is_404(self):
        response = self.admin_client.post(
            f"{ADMIN_URL}999999/process/",
            {"gateway_reference": "RF-1"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
