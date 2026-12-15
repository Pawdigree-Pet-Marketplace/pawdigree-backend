from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from common.models import TimeStampedModel
from services.models import Service

# A booking in one of these statuses holds its time slot.
ACTIVE_STATUSES = ("pending", "accepted")


class Booking(TimeStampedModel):
    """A customer's booking of one service at one time."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class PetType(models.TextChoices):
        DOG = "dog", "Dog"
        CAT = "cat", "Cat"
        RABBIT = "rabbit", "Rabbit"
        BIRD = "bird", "Bird"
        FISH = "fish", "Fish"
        OTHER = "other", "Other"

    class PaymentMethod(models.TextChoices):
        ONLINE = "online", "Online"
        AT_VISIT = "at_visit", "At visit"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PAID = "paid", "Paid"
        REFUNDED = "refunded", "Refunded"

    booking_id = models.BigAutoField(primary_key=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    service = models.ForeignKey(
        Service,
        on_delete=models.PROTECT,
        related_name="bookings",
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    payment_method = models.CharField(
        max_length=20,
        choices=PaymentMethod.choices,
        default=PaymentMethod.AT_VISIT,
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
    )
    payment_due_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    decision_reason = models.TextField(blank=True)
    group_id = models.UUIDField(null=True, blank=True, db_index=True, editable=False)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, editable=False)
    # Pet details, copied onto every booking of one request. Blank for
    # bookings made before these fields existed.
    pet_type = models.CharField(max_length=20, choices=PetType.choices, blank=True)
    pet_name = models.CharField(max_length=60, blank=True)
    pet_breed = models.CharField(max_length=80, blank=True)
    pet_age_months = models.PositiveIntegerField(null=True, blank=True)
    symptoms = models.TextField(blank=True)

    @property
    def can_pay(self):
        """Whether an online payment can currently be started for this booking."""
        return (
            self.status == self.Status.ACCEPTED
            and self.payment_method == self.PaymentMethod.ONLINE
            and self.payment_status == self.PaymentStatus.UNPAID
            and (self.payment_due_at is None or self.payment_due_at > timezone.now())
        )

    class Meta:
        ordering = ("start_at",)
        constraints = (
            models.CheckConstraint(
                condition=Q(end_at__gt=F("start_at")),
                name="booking_end_after_start",
            ),
            models.UniqueConstraint(
                fields=["service", "start_at"],
                condition=Q(status__in=ACTIVE_STATUSES),
                name="unique_active_booking_per_service_start",
            ),
        )

    def __str__(self):
        return f"{self.service.name} on {self.start_at:%Y-%m-%d %H:%M}"
