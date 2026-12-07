from datetime import timedelta

from django.test import TestCase

from accounts.models import User
from bookings.availability import range_availability, slot_problems
from bookings.models import Booking
from bookings.services import SlotConflict, create_bookings_bulk
from bookings.tests.helpers import add_slot, at, future_date, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user


class FreeStartTimeTests(TestCase):
    """Monday 09:00 to 12:00, 60 minute service."""

    def setUp(self):
        vendor = make_user("freestart_vendor", User.Role.VENDOR)
        self.customer = make_user("freestart_customer", User.Role.CUSTOMER)
        self.other = make_user("freestart_other", User.Role.CUSTOMER)
        business = make_business(vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])

        self.service = make_service(business, duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)

    def book(self, start, status=Booking.Status.ACCEPTED, minutes=60):
        return Booking.objects.create(
            customer=self.other,
            service=self.service,
            start_at=start,
            end_at=start + timedelta(minutes=minutes),
            status=status,
        )

    def problems(self, *starts):
        return slot_problems(self.service, self.customer, list(starts))

    def test_any_whole_minute_start_inside_the_window_is_fine(self):
        self.assertEqual(self.problems(at(self.day, 9, 30)), {})
        self.assertEqual(self.problems(at(self.day, 11, 0)), {})

    def test_session_must_end_inside_the_window(self):
        late = at(self.day, 11, 30)
        early = at(self.day, 8, 45)
        self.assertEqual(
            self.problems(late, early),
            {late: "outside_availability", early: "outside_availability"},
        )

    def test_seconds_are_refused(self):
        start = at(self.day, 9, 30).replace(second=15)
        self.assertEqual(self.problems(start), {start: "invalid_start_time"})

    def test_overlap_with_accepted_or_pending_booking_is_refused(self):
        self.book(at(self.day, 10, 0))
        self.book(at(self.day, 11, 0), status=Booking.Status.PENDING)
        for start in (at(self.day, 9, 30), at(self.day, 10, 30), at(self.day, 11, 0)):
            self.assertEqual(self.problems(start), {start: "already_booked"})

    def test_back_to_back_with_a_booking_is_fine(self):
        self.book(at(self.day, 10, 0))
        self.assertEqual(self.problems(at(self.day, 9, 0), at(self.day, 11, 0)), {})

    def test_declined_booking_does_not_block(self):
        self.book(at(self.day, 10, 0), status=Booking.Status.DECLINED)
        self.assertEqual(self.problems(at(self.day, 10, 30)), {})

    def test_two_requested_slots_cannot_overlap_each_other(self):
        first, second = at(self.day, 9, 0), at(self.day, 9, 30)
        self.assertEqual(
            self.problems(first, second), {second: "overlaps_another_slot"}
        )

    def test_bulk_books_a_free_start_and_blocks_an_overlap(self):
        start = at(self.day, 9, 30)
        _, bookings = create_bookings_bulk(self.customer, self.service, [start])
        self.assertEqual(bookings[0].end_at, at(self.day, 10, 30))

        with self.assertRaises(SlotConflict) as raised:
            create_bookings_bulk(self.other, self.service, [at(self.day, 10, 0)])
        self.assertEqual(raised.exception.detail["slots"][0]["reason"], "already_booked")

    def test_range_windows_subtract_bookings_and_drop_short_gaps(self):
        self.book(at(self.day, 10, 30), minutes=60)  # 10:30 to 11:30
        self.book(at(self.day, 9, 0), status=Booking.Status.PENDING, minutes=30)

        (entry,) = range_availability(self.service, self.day, self.day)

        # 09:30-10:30 is long enough; 11:30-12:00 is shorter than 60 minutes.
        self.assertEqual(
            entry["free_windows"], [(at(self.day, 9, 30), at(self.day, 10, 30))]
        )
        self.assertEqual(
            entry["pending_windows"], [(at(self.day, 9, 0), at(self.day, 9, 30))]
        )
        # Grid starts: 9:00 overlaps the pending booking, 10:00 and 11:00 the accepted one.
        self.assertEqual(entry["times"], [])
        self.assertEqual(entry["pending_times"], [at(self.day, 9, 0)])
