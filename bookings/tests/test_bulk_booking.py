from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connection
from django.test import TestCase, TransactionTestCase
from rest_framework.exceptions import ValidationError

from accounts.models import User
from bookings.models import Booking
from bookings.services import SlotConflict, create_bookings_bulk
from bookings.tests.helpers import add_slot, at, future_date, make_service
from cart.tests.helpers import make_business, make_user


class BulkBookingTests(TestCase):
    def setUp(self):
        vendor = make_user("bulkvendor", User.Role.VENDOR)
        self.customer = make_user("bulkcustomer", User.Role.CUSTOMER)
        self.other = make_user("bulkother", User.Role.CUSTOMER)
        self.service = make_service(make_business(vendor), duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)

    def test_one_pending_booking_per_slot_with_a_shared_group(self):
        starts = [at(self.day, 9), at(self.day, 10)]
        group_id, bookings = create_bookings_bulk(
            self.customer, self.service, starts, "Please call."
        )
        self.assertEqual(len(bookings), 2)
        self.assertEqual({b.group_id for b in bookings}, {group_id})
        self.assertEqual([b.start_at for b in bookings], starts)
        self.assertEqual(
            [b.end_at for b in bookings], [at(self.day, 10), at(self.day, 11)]
        )
        for booking in bookings:
            self.assertEqual(booking.customer, self.customer)
            self.assertEqual(booking.status, Booking.Status.PENDING)
            self.assertEqual(booking.notes, "Please call.")
        self.assertEqual(Booking.objects.filter(group_id=group_id).count(), 2)

    def test_price_is_a_snapshot_of_the_service_price(self):
        self.service.refresh_from_db()
        price = self.service.price
        group_id, _ = create_bookings_bulk(
            self.customer, self.service, [at(self.day, 9)]
        )
        self.service.price = price + 1
        self.service.save()
        self.assertEqual(Booking.objects.get(group_id=group_id).price, price)

    def test_one_bad_slot_creates_nothing(self):
        taken = at(self.day, 10)
        Booking.objects.create(
            customer=self.other, service=self.service,
            start_at=taken, end_at=at(self.day, 11),
        )
        with self.assertRaises(SlotConflict) as ctx:
            create_bookings_bulk(
                self.customer, self.service, [at(self.day, 9), taken]
            )
        self.assertEqual(ctx.exception.status_code, 409)
        slots = ctx.exception.detail["slots"]
        self.assertEqual(len(slots), 1)
        self.assertEqual(slots[0]["reason"], "already_booked")
        self.assertTrue(slots[0]["start_at"].endswith("+03:00"))
        self.assertEqual(Booking.objects.filter(customer=self.customer).count(), 0)

    def test_duplicate_or_empty_times_are_rejected(self):
        start = at(self.day, 9)
        with self.assertRaises(ValidationError):
            create_bookings_bulk(self.customer, self.service, [start, start])
        with self.assertRaises(ValidationError):
            create_bookings_bulk(self.customer, self.service, [])
        self.assertEqual(Booking.objects.count(), 0)


class BulkBookingConcurrencyTests(TransactionTestCase):
    def setUp(self):
        vendor = make_user("bulkrace_vendor", User.Role.VENDOR)
        self.customers = [
            make_user(f"bulkrace_customer{i}", User.Role.CUSTOMER) for i in range(2)
        ]
        self.service = make_service(make_business(vendor), duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)

    def test_two_requests_for_the_same_times_only_one_wins(self):
        barrier = Barrier(2)
        starts = [at(self.day, 9), at(self.day, 10)]

        def book(customer):
            try:
                barrier.wait(timeout=10)
                create_bookings_bulk(customer, self.service, starts)
                return "booked"
            except SlotConflict:
                return "conflict"
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(book, self.customers))

        self.assertCountEqual(results, ["booked", "conflict"])
        self.assertEqual(Booking.objects.count(), 2)
