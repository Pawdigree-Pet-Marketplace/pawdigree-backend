import uuid
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking
from bookings.notifications import notify_booking_status_changed
from bookings.tests.helpers import make_service
from cart.tests.helpers import make_business, make_user
from notification.models import Notification


class GroupDecisionNotificationTests(TestCase):
    def setUp(self):
        self.vendor = make_user("group_note_vendor", User.Role.VENDOR)
        self.customer = make_user("group_note_customer", User.Role.CUSTOMER)
        self.business = make_business(self.vendor)
        self.service = make_service(self.business)

    def make_group(self, count, with_group_id=True):
        """Bookings one after another, sharing a group_id unless told not to."""
        group_id = uuid.uuid4() if with_group_id else None
        first_start = timezone.now() + timedelta(days=2)
        bookings = []
        for i in range(count):
            start = first_start + timedelta(hours=2 * i)
            bookings.append(
                Booking.objects.create(
                    customer=self.customer,
                    service=self.service,
                    start_at=start,
                    end_at=start + timedelta(hours=1),
                    status=Booking.Status.PENDING,
                    group_id=group_id,
                )
            )
        return bookings

    def decide(self, booking, new_status, reason=""):
        booking.status = new_status
        booking.decision_reason = reason
        booking.save(update_fields=["status", "decision_reason"])
        notify_booking_status_changed(booking.pk, new_status)
        return Notification.objects.get(
            user=self.customer, reference_id=str(booking.pk)
        ).message

    def test_confirmed_booking_says_which_one_of_the_group_it_is(self):
        bookings = self.make_group(3)

        message = self.decide(bookings[1], Booking.Status.ACCEPTED)

        self.assertIn("(2 of 3 in your request)", message)
        self.assertTrue(message.endswith(" was confirmed."))

    def test_declined_booking_keeps_the_reason_after_the_group_context(self):
        bookings = self.make_group(3)

        message = self.decide(
            bookings[0], Booking.Status.DECLINED, reason="Fully booked."
        )

        self.assertIn("(1 of 3 in your request) was declined.", message)
        self.assertTrue(message.endswith(" Reason: Fully booked."))

    def test_booking_without_a_group_has_no_group_context(self):
        (booking,) = self.make_group(1, with_group_id=False)

        message = self.decide(booking, Booking.Status.ACCEPTED)

        self.assertNotIn("in your request", message)
        self.assertTrue(message.endswith(" was confirmed."))

    def test_group_of_one_has_no_group_context(self):
        (booking,) = self.make_group(1)

        message = self.decide(booking, Booking.Status.ACCEPTED)

        self.assertNotIn("in your request", message)

    def test_numbers_do_not_change_when_a_sibling_was_cancelled(self):
        bookings = self.make_group(3)
        Booking.objects.filter(pk=bookings[0].pk).update(
            status=Booking.Status.CANCELLED
        )

        message = self.decide(bookings[1], Booking.Status.ACCEPTED)

        self.assertIn("(2 of 3 in your request)", message)

    def test_completed_message_has_no_group_context(self):
        bookings = self.make_group(3)

        message = self.decide(bookings[0], Booking.Status.COMPLETED)

        self.assertNotIn("in your request", message)
        self.assertIn("is complete", message)
