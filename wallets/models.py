from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from common.models import TimeStampedModel


class WalletSettings(TimeStampedModel):
    """The single row of wallet settings an admin can change."""

    commission_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[
            MinValueValidator(Decimal("0.00")),
            MaxValueValidator(Decimal("100.00")),
        ],
        help_text="Share of each sale Pawdigree keeps. Applies to new earnings only.",
    )

    class Meta:
        verbose_name_plural = "wallet settings"

    def save(self, *args, **kwargs):
        # Always the one row. When it exists, keep its creation time, because
        # a new object would otherwise overwrite it with nothing.
        self.pk = 1
        created_at = (
            WalletSettings.objects.filter(pk=1)
            .values_list("created_at", flat=True)
            .first()
        )
        if created_at:
            self.created_at = created_at
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]

    def __str__(self):
        return f"Commission {self.commission_percent}%"


class WalletEntry(TimeStampedModel):
    """One line of a vendor's wallet ledger.

    Balances are never stored; they are added up from these rows. Every row
    is tagged with its business, so one ledger gives both the vendor's
    combined wallet and each business's own view. Net amounts are signed:
    earnings are positive, deductions and withdrawals are negative.
    """

    class Type(models.TextChoices):
        EARNING = "EARNING", "Earning"
        REFUND_DEDUCTION = "REFUND_DEDUCTION", "Refund deduction"
        WITHDRAWAL = "WITHDRAWAL", "Withdrawal"
        ADJUSTMENT = "ADJUSTMENT", "Adjustment"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        AVAILABLE = "AVAILABLE", "Available"
        VOIDED = "VOIDED", "Voided"

    vendor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="wallet_entries",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="wallet_entries",
    )
    # What this row came from. Bookings get their own link later.
    vendor_order = models.ForeignKey(
        "orders.VendorOrder",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="wallet_entries",
    )
    entry_type = models.CharField(max_length=20, choices=Type.choices)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    gross_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    # The rate used when the row was created, so a later change never alters history.
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    net_amount = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.CharField(max_length=255, blank=True)
    # When a pending earning became available.
    available_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name_plural = "wallet entries"
        indexes = (
            models.Index(fields=["vendor", "business"]),
            models.Index(fields=["vendor", "status"]),
        )
        constraints = (
            models.UniqueConstraint(
                fields=["vendor_order"],
                condition=Q(entry_type="EARNING"),
                name="unique_earning_per_vendor_order",
            ),
            models.CheckConstraint(
                condition=~Q(entry_type="EARNING")
                | Q(net_amount=F("gross_amount") - F("commission_amount")),
                name="earning_net_is_gross_minus_commission",
            ),
        )

    def __str__(self):
        return f"{self.entry_type} {self.net_amount} ({self.status})"
