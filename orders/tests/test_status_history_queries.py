from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from orders.tests.test_vendor_orders import VendorOrderTestCase


class OrderListQueryTests(VendorOrderTestCase):
    def count_list_queries(self):
        client = APIClient()
        client.force_authenticate(user=self.customer)
        with CaptureQueriesContext(connection) as queries:
            response = client.get(reverse("customer-order-list"))
        self.assertEqual(response.status_code, 200)
        return len(queries)

    def test_status_history_does_not_add_queries_per_order(self):
        self.make_paid_order()
        one_order = self.count_list_queries()

        self.make_paid_order()
        two_orders = self.count_list_queries()

        self.assertEqual(one_order, two_orders)
