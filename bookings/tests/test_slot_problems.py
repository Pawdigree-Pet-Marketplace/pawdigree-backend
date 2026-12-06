from datetime import datetime, timedelta

from django.test import TestCase

from accounts.models import User
from bookings.availability import booking_tz, slot_problems
from bookings.models import Booking
from bookings.tests.helpers import add_slot, at, future_date, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user
from services.models import Service


class SlotProblemsTests(TestCase):
    def setUp(self):
        vendor = make_user("problemsvendor", User.Role.VENDOR)
        self.customer = make_user("problemscustomer", User.Role.CUSTOMER)
        self.other = make_user("problemsother", User.Role.CUSTOMER)
        self.business = make_business(vendor)
        self.business.business_type = Business.BusinessType.SERVICE_PROVIDER
        self.business.save(update_fields=["business_type"])

        self.service = make_service(self.business, duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)

    def book(self, customer, service, start, status_value=Booking.Status.PENDING):
        return Booking.objects.create(
            customer=customer,
            service=service,
            start_at=start,
            end_at=start + timedelta(minutes=service.duration),
            status=status_value,
        )

    def test_free_slots_have_no_problems(self):
        starts = [at(self.day, 9), at(self.day, 10)]
        self.assertEqual(slot_problems(self.service, self.customer, starts), {})

    def test_unavailable_service(self):
        self.service.availability_status = Service.AvailabilityStatus.UNAVAILABLE
        self.service.save()
        start = at(self.day, 9)
        self.assertEqual(
            slot_problems(self.service, self.customer, [start]),
            {start: "service_unavailable"},
        )

    def test_past_time(self):
        yesterday = datetime.now(booking_tz()).date() - timedelta(days=1)
        start = at(yesterday, 9)
        self.assertEqual(
            slot_problems(self.service, self.customer, [start]),
            {start: "in_the_past"},
        )

    def test_outside_hours(self):
        after_hours = at(self.day, 13)
        crosses_window_end = at(self.day, 11, 30)
        self.assertEqual(
            slot_problems(
                self.service, self.customer, [after_hours, crosses_window_end]
            ),
            {
                after_hours: "outside_availability",
                crosses_window_end: "outside_availability",
            },
        )

    def test_off_the_grid_start_inside_the_window_is_fine(self):
        start = at(self.day, 9, 30)
        self.assertEqual(slot_problems(self.service, self.customer, [start]), {})

    def test_closed_weekday(self):
        tuesday = at(future_date(weekday=1), 9)
        self.assertEqual(
            slot_problems(self.service, self.customer, [tuesday]),
            {tuesday: "outside_availability"},
        )

    def test_taken_by_someone_else(self):
        start = at(self.day, 10)
        self.book(self.other, self.service, start)
        self.assertEqual(
            slot_problems(self.service, self.customer, [start]),
            {start: "already_booked"},
        )

    def test_own_booking_of_the_same_time_counts_as_already_booked(self):
        start = at(self.day, 10)
        self.book(self.customer, self.service, start)
        self.assertEqual(
            slot_problems(self.service, self.customer, [start]),
            {start: "already_booked"},
        )

    def test_declined_booking_frees_the_time(self):
        start = at(self.day, 10)
        self.book(self.other, self.service, start, Booking.Status.DECLINED)
        self.assertEqual(slot_problems(self.service, self.customer, [start]), {})

    def test_overlap_with_own_booking_on_another_service(self):
        other_service = make_service(self.business, duration=90)
        self.book(self.customer, other_service, at(self.day, 9))  # 9:00-10:30
        start = at(self.day, 10)
        self.assertEqual(
            slot_problems(self.service, self.customer, [start]),
            {start: "overlaps_your_booking"},
        )

    def test_someone_elses_booking_on_another_service_is_not_an_overlap(self):
        other_service = make_service(self.business, duration=90)
        self.book(self.other, other_service, at(self.day, 9))
        self.assertEqual(
            slot_problems(self.service, self.customer, [at(self.day, 10)]), {}
        )

    def test_every_problem_is_reported_in_one_call(self):
        taken = at(self.day, 10)
        self.book(self.other, self.service, taken)
        free = at(self.day, 9)
        late = at(self.day, 13)
        self.assertEqual(
            slot_problems(self.service, self.customer, [free, taken, late]),
            {taken: "already_booked", late: "outside_availability"},
        )
