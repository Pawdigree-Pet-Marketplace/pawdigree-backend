from datetime import timedelta
from decimal import Decimal
from itertools import count

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking
from bookings.tests.helpers import make_service

from . import tests as pt
from .models import BookingPayment
from .services import process_gateway_event

_slots = count(3)


class BookingPaymentCase(pt.SandboxCase):
    """An accepted online booking, ready to be paid with the sandbox gateway."""

    def setUp(self):
        super().setUp()
        self.service = make_service(self.business)
        self.booking = self.make_booking()

    def make_booking(self, **overrides):
        start = timezone.now() + timedelta(days=next(_slots))
        values = {
            "customer": self.customer,
            "service": self.service,
            "start_at": start,
            "end_at": start + timedelta(hours=1),
            "status": Booking.Status.ACCEPTED,
            "payment_method": Booking.PaymentMethod.ONLINE,
            "payment_due_at": timezone.now() + timedelta(hours=24),
            "price": Decimal("30000.00"),
        }
        values.update(overrides)
        return Booking.objects.create(**values)

    def pay(self, booking=None, user=None, method="card"):
        booking = booking or self.booking
        url = reverse("booking-pay", args=[booking.pk])
        return self.api_client(user or self.customer).post(
            url, {"method": method}, format="json"
        )

    def payment_status(self, booking=None):
        booking = booking or self.booking
        url = reverse("booking-payment-status", args=[booking.pk])
        return self.api_client(self.customer).get(url)

    def started_payment(self):
        response = self.pay()
        self.assertEqual(response.status_code, 201)
        return BookingPayment.objects.get(booking=self.booking)


class StartBookingPaymentTests(BookingPaymentCase):
    def test_creates_a_pending_payment_with_the_booking_price(self):
        payment = self.started_payment()
        self.assertEqual(payment.status, BookingPayment.Status.PENDING)
        self.assertEqual(payment.amount, Decimal("30000.00"))
        self.assertEqual(payment.currency, "UGX")
        self.assertEqual(payment.method, "card")
        self.assertTrue(payment.gateway_reference.startswith("PAW-BK-"))
        self.assertTrue(payment.payment_url.startswith("http://frontend.test/sandbox-pay?"))
        self.assertIn(payment.gateway_reference, payment.payment_url)

    def test_the_amount_cannot_be_sent_by_the_client(self):
        url = reverse("booking-pay", args=[self.booking.pk])
        response = self.api_client(self.customer).post(
            url, {"method": "card", "amount": "1"}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        payment = BookingPayment.objects.get(booking=self.booking)
        self.assertEqual(payment.amount, Decimal("30000.00"))

    def test_login_is_required(self):
        url = reverse("booking-pay", args=[self.booking.pk])
        response = self.api_client().post(url, {"method": "card"}, format="json")
        self.assertEqual(response.status_code, 401)

    def test_another_customers_booking_is_not_found(self):
        other = pt.make_user("other@test.com", User.Role.CUSTOMER)
        response = self.pay(user=other)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(BookingPayment.objects.count(), 0)

    def test_a_vendor_cannot_pay(self):
        response = self.pay(user=self.vendor)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(BookingPayment.objects.count(), 0)

    def test_an_at_visit_booking_cannot_be_paid_online(self):
        booking = self.make_booking(payment_method=Booking.PaymentMethod.AT_VISIT)
        self.assertEqual(self.pay(booking).status_code, 400)
        self.assertEqual(BookingPayment.objects.count(), 0)

    def test_a_booking_that_is_not_accepted_cannot_be_paid(self):
        booking = self.make_booking(status=Booking.Status.PENDING)
        self.assertEqual(self.pay(booking).status_code, 400)
        self.assertEqual(BookingPayment.objects.count(), 0)

    def test_a_booking_past_its_deadline_cannot_be_paid(self):
        booking = self.make_booking(
            payment_due_at=timezone.now() - timedelta(hours=1)
        )
        self.assertEqual(self.pay(booking).status_code, 400)
        self.assertEqual(BookingPayment.objects.count(), 0)

    def test_an_already_paid_booking_cannot_be_paid_again(self):
        booking = self.make_booking(payment_status=Booking.PaymentStatus.PAID)
        self.assertEqual(self.pay(booking).status_code, 400)

    def test_an_unknown_method_is_refused(self):
        self.assertEqual(self.pay(method="bitcoin").status_code, 400)
        self.assertEqual(BookingPayment.objects.count(), 0)

    def test_a_method_that_is_not_enabled_is_refused(self):
        with override_settings(PAYMENT_AVAILABLE_METHODS=()):
            response = self.pay()
        self.assertNotEqual(response.status_code, 201)
        self.assertEqual(BookingPayment.objects.count(), 0)

    def test_a_second_start_returns_the_same_payment(self):
        first = self.pay()
        second = self.pay()
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(BookingPayment.objects.filter(booking=self.booking).count(), 1)


class SettleBookingPaymentTests(BookingPaymentCase):
    def reload(self, payment):
        payment.refresh_from_db()
        self.booking.refresh_from_db()
        return payment

    def test_success_marks_the_booking_paid(self):
        payment = self.started_payment()
        process_gateway_event(self.event(payment))
        self.reload(payment)
        self.assertEqual(payment.status, BookingPayment.Status.PAID)
        self.assertIsNotNone(payment.paid_at)
        self.assertEqual(self.booking.payment_status, Booking.PaymentStatus.PAID)

    def test_the_same_event_twice_changes_nothing(self):
        payment = self.started_payment()
        process_gateway_event(self.event(payment))
        self.reload(payment)
        paid_at = payment.paid_at
        process_gateway_event(self.event(payment))
        self.reload(payment)
        self.assertEqual(payment.status, BookingPayment.Status.PAID)
        self.assertEqual(payment.paid_at, paid_at)
        self.assertEqual(BookingPayment.objects.count(), 1)

    def test_failure_keeps_the_booking_unpaid(self):
        payment = self.started_payment()
        process_gateway_event(
            self.event(payment, succeeded=False, failure_reason="Declined")
        )
        self.reload(payment)
        self.assertEqual(payment.status, BookingPayment.Status.FAILED)
        self.assertEqual(payment.failure_reason, "Declined")
        self.assertEqual(self.booking.payment_status, Booking.PaymentStatus.UNPAID)

    def test_the_customer_can_try_again_after_a_failure(self):
        payment = self.started_payment()
        process_gateway_event(self.event(payment, succeeded=False))
        response = self.pay()
        self.assertEqual(response.status_code, 201)
        self.assertNotEqual(response.data["id"], payment.pk)
        self.assertEqual(BookingPayment.objects.filter(booking=self.booking).count(), 2)

    def test_a_wrong_amount_needs_a_refund_and_the_booking_stays_unpaid(self):
        payment = self.started_payment()
        process_gateway_event(self.event(payment, amount=Decimal(1)))
        self.reload(payment)
        self.assertEqual(payment.status, BookingPayment.Status.REFUND_REQUIRED)
        self.assertEqual(self.booking.payment_status, Booking.PaymentStatus.UNPAID)

    def test_a_booking_cancelled_meanwhile_needs_a_refund(self):
        payment = self.started_payment()
        Booking.objects.filter(pk=self.booking.pk).update(
            status=Booking.Status.CANCELLED
        )
        process_gateway_event(self.event(payment))
        self.reload(payment)
        self.assertEqual(payment.status, BookingPayment.Status.REFUND_REQUIRED)
        self.assertEqual(self.booking.payment_status, Booking.PaymentStatus.UNPAID)


class BookingPaymentStatusViewTests(BookingPaymentCase):
    def test_the_owner_sees_the_latest_payment(self):
        payment = self.started_payment()
        response = self.payment_status()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], payment.pk)
        self.assertEqual(response.data["status"], "PENDING")
        self.assertEqual(response.data["booking_payment_status"], "unpaid")

    def test_it_shows_paid_after_settlement(self):
        payment = self.started_payment()
        process_gateway_event(self.event(payment))
        response = self.payment_status()
        self.assertEqual(response.data["status"], "PAID")
        self.assertEqual(response.data["booking_payment_status"], "paid")

    def test_no_payment_is_a_404(self):
        self.assertEqual(self.payment_status().status_code, 404)

    def test_another_customer_gets_a_404(self):
        self.started_payment()
        other = pt.make_user("other@test.com", User.Role.CUSTOMER)
        url = reverse("booking-payment-status", args=[self.booking.pk])
        self.assertEqual(self.api_client(other).get(url).status_code, 404)
