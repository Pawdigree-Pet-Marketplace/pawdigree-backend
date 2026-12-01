from rest_framework.exceptions import ValidationError

from orders.models import VendorOrder, VendorOrderStatusEvent
from orders.serializers import OrderSerializer
from orders.services import change_status, mark_paid
from orders.tests.test_vendor_orders import VendorOrderTestCase

_S = VendorOrder.Status


def statuses(vendor_order):
    return list(vendor_order.status_events.values_list("to_status", flat=True))


class StatusHistoryTests(VendorOrderTestCase):
    def test_unpaid_order_has_no_history(self):
        order = self.make_unpaid_order()

        self.assertEqual(VendorOrderStatusEvent.objects.count(), 0)
        for vendor_order in order.vendor_orders.all():
            self.assertEqual(statuses(vendor_order), [])

    def test_payment_records_paid_for_every_vendor_order(self):
        order = self.make_paid_order()

        self.assertEqual(VendorOrderStatusEvent.objects.count(), 2)
        for vendor_order in order.vendor_orders.all():
            event = vendor_order.status_events.get()
            self.assertEqual(event.from_status, _S.PENDING_PAYMENT)
            self.assertEqual(event.to_status, _S.PAID)
            self.assertIsNone(event.changed_by)

    def test_paying_twice_does_not_repeat_the_event(self):
        order = self.make_paid_order()

        mark_paid(order.pk)

        self.assertEqual(VendorOrderStatusEvent.objects.count(), 2)

    def test_vendor_change_records_who_and_what(self):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)

        change_status(vendor_order.pk, _S.PROCESSING, self.vendor_one)

        event = vendor_order.status_events.latest("id")
        self.assertEqual(event.from_status, _S.PAID)
        self.assertEqual(event.to_status, _S.PROCESSING)
        self.assertEqual(event.changed_by, self.vendor_one)

    def test_full_delivery_gives_an_ordered_timeline(self):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)

        for status in (_S.PROCESSING, _S.SHIPPED, _S.DELIVERED):
            change_status(vendor_order.pk, status, self.vendor_one)

        self.assertEqual(
            statuses(vendor_order),
            [_S.PAID, _S.PROCESSING, _S.SHIPPED, _S.DELIVERED],
        )

    def test_changes_to_one_vendor_order_leave_the_other_alone(self):
        order = self.make_paid_order()
        first = self.vendor_order(order, self.business_one)
        second = self.vendor_order(order, self.business_two)

        change_status(first.pk, _S.PROCESSING, self.vendor_one)

        self.assertEqual(statuses(first), [_S.PAID, _S.PROCESSING])
        self.assertEqual(statuses(second), [_S.PAID])

    def test_admin_change_is_recorded(self):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)

        change_status(vendor_order.pk, _S.PROCESSING, self.admin)

        event = vendor_order.status_events.latest("id")
        self.assertEqual(event.changed_by, self.admin)

    def test_cancelling_a_paid_order_is_recorded(self):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)

        change_status(vendor_order.pk, _S.CANCELLED, self.vendor_one, "Out of stock")

        self.assertEqual(statuses(vendor_order), [_S.PAID, _S.CANCELLED])

    def test_a_refused_change_records_nothing(self):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)

        with self.assertRaises(ValidationError):
            change_status(vendor_order.pk, _S.DELIVERED, self.vendor_one)

        self.assertEqual(statuses(vendor_order), [_S.PAID])


class CustomerStatusHistoryPayloadTests(VendorOrderTestCase):
    def test_order_payload_shows_status_and_time_only(self):
        order = self.make_paid_order()
        vendor_order = self.vendor_order(order, self.business_one)
        change_status(vendor_order.pk, _S.PROCESSING, self.vendor_one)

        data = OrderSerializer(order).data

        histories = [vo["status_history"] for vo in data["vendor_orders"]]
        self.assertEqual(sorted(len(h) for h in histories), [1, 2])
        for history in histories:
            for event in history:
                self.assertEqual(set(event.keys()), {"status", "created_at"})

    def test_unpaid_order_payload_has_an_empty_history(self):
        order = self.make_unpaid_order()

        data = OrderSerializer(order).data

        for vendor_order in data["vendor_orders"]:
            self.assertEqual(vendor_order["status_history"], [])
