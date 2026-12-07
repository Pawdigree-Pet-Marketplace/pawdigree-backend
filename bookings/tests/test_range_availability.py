from datetime import datetime, timedelta

from django.test import TestCase

from accounts.models import User
from bookings.availability import booking_tz, range_availability
from bookings.models import Booking
from bookings.tests.helpers import add_slot, at, future_date, make_service
from businesses.models import Business
from cart.tests.helpers import make_business, make_user
from services.models import Service


class RangeAvailabilityTests(TestCase):
    def setUp(self):
        vendor = make_user("range_vendor", User.Role.VENDOR)
        self.customer = make_user("range_customer", User.Role.CUSTOMER)
        business = make_business(vendor)
        business.business_type = Business.BusinessType.SERVICE_PROVIDER
        business.save(update_fields=["business_type"])
        self.service = make_service(business, duration=60)
        add_slot(self.service, weekday=0, start_hour=9, end_hour=12)
        self.day = future_date(weekday=0)

    def hold(self, hour, status):
        return Booking.objects.create(
            customer=self.customer,
            service=self.service,
            start_at=at(self.day, hour),
            end_at=at(self.day, hour + 1),
            status=status,
        )

    def monday(self):
        return range_availability(self.service, self.day, self.day)[0]

    def test_every_date_is_returned_even_when_closed(self):
        last = self.day + timedelta(days=6)
        days = range_availability(self.service, self.day, last)
        self.assertEqual(
            [d["date"] for d in days],
            [self.day + timedelta(days=i) for i in range(7)],
        )
        self.assertEqual(
            days[0]["times"], [at(self.day, 9), at(self.day, 10), at(self.day, 11)]
        )
        for closed in days[1:]:
            self.assertEqual(closed["times"], [])
            self.assertEqual(closed["pending_times"], [])

    def test_two_windows_give_sorted_consecutive_times(self):
        add_slot(self.service, weekday=0, start_hour=14, end_hour=16)
        self.assertEqual(
            self.monday()["times"],
            [at(self.day, h) for h in (9, 10, 11, 14, 15)],
        )

    def test_pending_is_listed_separately_and_accepted_is_hidden(self):
        self.hold(9, Booking.Status.PENDING)
        self.hold(10, Booking.Status.ACCEPTED)
        day = self.monday()
        self.assertEqual(day["times"], [at(self.day, 11)])
        self.assertEqual(day["pending_times"], [at(self.day, 9)])

    def test_declined_and_cancelled_release_their_time(self):
        self.hold(9, Booking.Status.DECLINED)
        self.hold(10, Booking.Status.CANCELLED)
        day = self.monday()
        self.assertEqual(
            day["times"], [at(self.day, 9), at(self.day, 10), at(self.day, 11)]
        )
        self.assertEqual(day["pending_times"], [])

    def test_unavailable_service_has_no_times_at_all(self):
        self.hold(9, Booking.Status.PENDING)
        self.service.availability_status = Service.AvailabilityStatus.UNAVAILABLE
        self.service.save(update_fields=["availability_status"])
        day = self.monday()
        self.assertEqual(day["times"], [])
        self.assertEqual(day["pending_times"], [])

    def test_past_times_are_never_returned(self):
        for weekday in range(1, 7):
            add_slot(self.service, weekday=weekday, start_hour=9, end_hour=12)
        today = datetime.now(booking_tz()).date()
        days = range_availability(
            self.service, today - timedelta(days=7), today - timedelta(days=1)
        )
        self.assertEqual(len(days), 7)
        self.assertTrue(all(d["times"] == [] for d in days))

    def test_a_62_day_range_uses_two_queries(self):
        with self.assertNumQueries(2):
            days = range_availability(
                self.service, self.day, self.day + timedelta(days=61)
            )
        self.assertEqual(len(days), 62)
