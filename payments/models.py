from django.conf import settings
from django.db import models

from common.models import TimeStampedModel
from orders.models import Order


class Payment(TimeStampedModel):
    """The single payment made for one order."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PAID = "PAID", "Paid"
        FAILED = "FAILED", "Failed"
        REFUND_REQUIRED = "REFUND_REQUIRED", "Refund required"
        REFUNDED = "REFUNDED", "Refunded"

    order = models.OneToOneField(
        Order,
        on_delete=models.PROTECT,
        related_name="payment",
    )
    method = models.CharField(max_length=30)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    gateway_reference = models.CharField(max_length=100, unique=True)
    gateway_transaction_id = models.CharField(max_length=100, blank=True)
    payment_url = models.URLField(max_length=500, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    gateway_payload = models.JSONField(default=dict, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Payment {self.gateway_reference} ({self.status})"


class PaymentRefund(TimeStampedModel):
    """An administrator's record that a payment was paid back to the customer.

    One refund per payment: the one-to-one link is what stops a payment from
    being refunded twice. created_at is when the administrator recorded it.
    """

    payment = models.OneToOneField(
        Payment,
        on_delete=models.PROTECT,
        related_name="refund",
    )
    refunded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="payment_refunds",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    reason = models.CharField(max_length=500, blank=True)
    gateway_reference = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return f"Refund {self.gateway_reference} for payment {self.payment_id}"


class SavedPaymentPreference(TimeStampedModel):
    """A customer's saved mobile money payment preference.

    One preference per customer. Stores only the provider and normalized
    phone number. PINs and card details are never stored.
    """

    class Provider(models.TextChoices):
        AIRTEL_MONEY = "airtel_money", "Airtel Money"
        MTN_MOMO = "mtn_momo", "MTN Mobile Money"

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_payment_preferences",
        limit_choices_to={"role": "CUSTOMER"},
    )
    provider = models.CharField(
        max_length=30,
        choices=Provider.choices,
    )
    phone_number = models.CharField(
        max_length=20,
        help_text="Normalized Ugandan mobile number (07XXXXXXXX).",
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("customer",),
                name="one_saved_payment_preference_per_customer",
            ),
        )

    def __str__(self):
        return f"{self.customer} - {self.get_provider_display()} ({self.phone_number})"


class BookingPayment(TimeStampedModel):
    """A payment for one online booking.

    A booking can have several attempts, but only one pending or paid payment
    at a time. Refunds are not handled here yet.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PAID = "PAID", "Paid"
        FAILED = "FAILED", "Failed"
        REFUND_REQUIRED = "REFUND_REQUIRED", "Refund required"

    booking = models.ForeignKey(
        "bookings.Booking",
        on_delete=models.PROTECT,
        related_name="payments",
    )
    method = models.CharField(max_length=30)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    gateway_reference = models.CharField(max_length=100, unique=True)
    gateway_transaction_id = models.CharField(max_length=100, blank=True)
    payment_url = models.URLField(max_length=500, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    gateway_payload = models.JSONField(default=dict, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("booking",),
                condition=models.Q(status__in=("PENDING", "PAID")),
                name="one_open_payment_per_booking",
            ),
        )

    def __str__(self):
        return f"Booking payment {self.gateway_reference} ({self.status})"
