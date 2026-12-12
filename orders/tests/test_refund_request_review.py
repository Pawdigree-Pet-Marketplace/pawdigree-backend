from decimal import Decimal

from rest_framework.test import APIClient

from accounts.models import User
from audit.models import AuditLog
from cart.tests.helpers import make_user
from notification.models import Notification
from orders.models import RefundRequest, VendorOrder
from orders.services import change_status
from orders.tests.test_vendor_orders import VendorOrderTestCase
from wallets.models import WalletEntry

ADMIN_URL = "/api/orders/admin/refund-requests/"
CUSTOMER_URL = "/api/orders/refund-requests/"


class RefundRequestReviewTests(VendorOrderTestCase):
    def setUp(self):
        super().setUp()
        self.system_admin = make_user("sysadmin1", User.Role.SYSTEM_ADMIN)
        self.admin_client = self.client_for(self.admin)

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def make_request(self, status=RefundRequest.Status.REQUESTED):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)
        return RefundRequest.objects.create(
            vendor_order=vendor_order,
            customer=self.customer,
            reason=RefundRequest.Reason.DAMAGED,
            description="Arrived broken",
            amount=Decimal("20.00"),
            status=status,
        )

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

    def url(self, refund, action=""):
        return f"{ADMIN_URL}{refund.pk}/{action}"

    # list and detail

    def test_admin_and_system_admin_can_list_requests(self):
        self.make_request()

        for user in (self.admin, self.system_admin):
            response = self.client_for(user).get(ADMIN_URL)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.data), 1)
            self.assertEqual(response.data[0]["customer_email"], "buyer1@example.com")
            self.assertEqual(response.data[0]["business_name"], "Paws Place")

    def test_the_list_can_be_filtered_by_status(self):
        self.make_request()
        self.make_request(status=RefundRequest.Status.REJECTED)

        requested = self.admin_client.get(ADMIN_URL, {"status": "requested"})
        rejected = self.admin_client.get(ADMIN_URL, {"status": "REJECTED"})
        bad = self.admin_client.get(ADMIN_URL, {"status": "NOPE"})

        self.assertEqual(len(requested.data), 1)
        self.assertEqual(requested.data[0]["status"], "REQUESTED")
        self.assertEqual(len(rejected.data), 1)
        self.assertEqual(bad.status_code, 400)

    def test_the_detail_shows_one_request(self):
        refund = self.make_request()

        response = self.admin_client.get(self.url(refund))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], refund.pk)
        self.assertEqual(response.data["description"], "Arrived broken")
        self.assertEqual(self.admin_client.get(f"{ADMIN_URL}999999/").status_code, 404)

    def test_customers_vendors_and_anonymous_users_are_refused(self):
        refund = self.make_request()

        for client in (
            self.client_for(self.customer),
            self.client_for(self.vendor_one),
        ):
            self.assertEqual(client.get(ADMIN_URL).status_code, 403)
            self.assertEqual(client.post(self.url(refund, "approve/")).status_code, 403)
            self.assertEqual(
                client.post(self.url(refund, "reject/"), {"reason": "x"}).status_code,
                403,
            )
        self.assertIn(APIClient().get(ADMIN_URL).status_code, (401, 403))

    # approve

    def test_approving_marks_the_request_and_moves_no_money(self):
        refund = self.make_request()
        wallet_entries = WalletEntry.objects.count()

        response = self.admin_client.post(self.url(refund, "approve/"))

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "APPROVED")
        refund.refresh_from_db()
        self.assertEqual(refund.status, RefundRequest.Status.APPROVED)
        self.assertEqual(refund.reviewed_by, self.admin)
        self.assertIsNotNone(refund.reviewed_at)
        self.assertEqual(WalletEntry.objects.count(), wallet_entries)
        self.assertEqual(
            AuditLog.objects.filter(action="refund_request.approved").count(), 1
        )

    def test_a_request_cannot_be_approved_twice(self):
        refund = self.make_request()
        self.admin_client.post(self.url(refund, "approve/"))

        response = self.admin_client.post(self.url(refund, "approve/"))

        self.assertEqual(response.status_code, 400)

    def test_a_processed_or_rejected_request_cannot_be_approved(self):
        for status in (RefundRequest.Status.PROCESSED, RefundRequest.Status.REJECTED):
            refund = self.make_request(status=status)
            response = self.admin_client.post(self.url(refund, "approve/"))
            self.assertEqual(response.status_code, 400)

    # reject

    def test_rejecting_needs_a_reason(self):
        refund = self.make_request()

        missing = self.admin_client.post(self.url(refund, "reject/"), {}, format="json")
        blank = self.admin_client.post(
            self.url(refund, "reject/"), {"reason": "   "}, format="json"
        )

        self.assertEqual(missing.status_code, 400)
        self.assertEqual(blank.status_code, 400)
        refund.refresh_from_db()
        self.assertEqual(refund.status, RefundRequest.Status.REQUESTED)

    def test_rejecting_stores_the_reason_and_moves_no_money(self):
        refund = self.make_request()
        wallet_entries = WalletEntry.objects.count()

        response = self.admin_client.post(
            self.url(refund, "reject/"), {"reason": "Outside our policy"}, format="json"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "REJECTED")
        self.assertEqual(response.data["rejection_reason"], "Outside our policy")
        refund.refresh_from_db()
        self.assertEqual(refund.reviewed_by, self.admin)
        self.assertEqual(WalletEntry.objects.count(), wallet_entries)
        self.assertEqual(
            AuditLog.objects.filter(action="refund_request.rejected").count(), 1
        )

    def test_an_approved_request_can_still_be_rejected(self):
        refund = self.make_request(status=RefundRequest.Status.APPROVED)

        response = self.admin_client.post(
            self.url(refund, "reject/"), {"reason": "Changed our mind"}, format="json"
        )

        self.assertEqual(response.status_code, 200, response.data)

    def test_a_processed_or_rejected_request_cannot_be_rejected(self):
        for status in (RefundRequest.Status.PROCESSED, RefundRequest.Status.REJECTED):
            refund = self.make_request(status=status)
            response = self.admin_client.post(
                self.url(refund, "reject/"), {"reason": "No"}, format="json"
            )
            self.assertEqual(response.status_code, 400)

    # notifications

    def test_submitting_a_request_notifies_the_admins(self):
        vendor_order = self.delivered_vendor_order()

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client_for(self.customer).post(
                CUSTOMER_URL,
                {
                    "vendor_order": vendor_order.pk,
                    "reason": "DAMAGED",
                    "description": "Arrived broken",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(
            Notification.objects.filter(
                user=self.admin, type="REFUND_REQUEST_NEW"
            ).exists()
        )

    def test_approving_notifies_the_customer(self):
        refund = self.make_request()

        with self.captureOnCommitCallbacks(execute=True):
            self.admin_client.post(self.url(refund, "approve/"))

        note = Notification.objects.get(
            user=self.customer, type="REFUND_REQUEST_APPROVED"
        )
        self.assertEqual(note.reference_type, "refund_request")
        self.assertEqual(note.reference_id, str(refund.pk))

    def test_rejecting_notifies_the_customer_with_the_reason(self):
        refund = self.make_request()

        with self.captureOnCommitCallbacks(execute=True):
            self.admin_client.post(
                self.url(refund, "reject/"),
                {"reason": "Outside our policy"},
                format="json",
            )

        note = Notification.objects.get(
            user=self.customer, type="REFUND_REQUEST_REJECTED"
        )
        self.assertIn("Outside our policy", note.message)
