from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from common.models import TimeStampedModel

from .crypto import decrypt, encrypt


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
    hold_days = models.PositiveSmallIntegerField(
        default=3,
        validators=[MaxValueValidator(90)],
        help_text=(
            "Days after delivery before earnings can be withdrawn. 0 releases "
            "them straight away. Applies to future deliveries only."
        ),
    )

    min_withdrawal_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("50000.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Smallest amount a vendor can withdraw in one request.",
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
    # The withdrawal this row reserves money for, on withdrawal rows only.
    withdrawal = models.ForeignKey(
        "wallets.Withdrawal",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="wallet_entries",
    )
    # The refund request this row pays for, on refund deduction rows only.
    refund_request = models.ForeignKey(
        "orders.RefundRequest",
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
    # When the hold ends for a delivered earning. Empty until delivery.
    release_at = models.DateTimeField(null=True, blank=True)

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
            models.UniqueConstraint(
                fields=["withdrawal"],
                condition=Q(entry_type="WITHDRAWAL", net_amount__lt=0),
                name="one_reservation_per_withdrawal",
            ),
            models.UniqueConstraint(
                fields=["refund_request"],
                condition=Q(entry_type="REFUND_DEDUCTION"),
                name="one_deduction_per_refund_request",
            ),
        )

    def __str__(self):
        return f"{self.entry_type} {self.net_amount} ({self.status})"


class PayoutMethod(TimeStampedModel):
    """Where a vendor wants withdrawals sent.

    The account number (a phone number for mobile money) is stored encrypted.
    Only the last four digits are kept in plain text, for masked display.
    """

    class Kind(models.TextChoices):
        MOBILE_MONEY = "MOBILE_MONEY", "Mobile money"
        BANK = "BANK", "Bank transfer"

    vendor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="payout_methods",
    )
    kind = models.CharField(max_length=15, choices=Kind.choices)
    # The mobile money network, or the bank's name.
    provider = models.CharField(max_length=100)
    account_name = models.CharField(max_length=120)
    account_number_encrypted = models.TextField()
    last_digits = models.CharField(max_length=4)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ("-is_default", "-created_at", "-id")
        constraints = (
            models.UniqueConstraint(
                fields=["vendor"],
                condition=Q(is_default=True),
                name="one_default_payout_method_per_vendor",
            ),
        )

    def set_account_number(self, number):
        self.account_number_encrypted = encrypt(number)
        self.last_digits = number[-4:]

    @property
    def account_number(self):
        """The full number. Only for admin payout screens, never for vendor responses."""
        return decrypt(self.account_number_encrypted)

    @property
    def masked_account(self):
        return f"****{self.last_digits}"

    def __str__(self):
        return f"{self.provider} {self.masked_account}"


class Withdrawal(TimeStampedModel):
    """A vendor's request to be paid out from one business's wallet.

    The money is reserved by a negative ledger row when the request is made.
    The payout details are copied here, still encrypted, so deleting a saved
    payout method never changes a payout that was already requested.
    """

    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        PAID = "PAID", "Paid"

    vendor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="withdrawals",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="withdrawals",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    currency = models.CharField(max_length=10)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.REQUESTED,
    )
    payout_method = models.ForeignKey(
        PayoutMethod,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="withdrawals",
    )
    payout_kind = models.CharField(max_length=15, choices=PayoutMethod.Kind.choices)
    payout_provider = models.CharField(max_length=100)
    payout_account_name = models.CharField(max_length=120)
    payout_account_encrypted = models.TextField()
    payout_last_digits = models.CharField(max_length=4)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_withdrawals",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    transfer_reference = models.CharField(max_length=100, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = (models.Index(fields=["vendor", "status"]),)
        constraints = (
            models.UniqueConstraint(
                fields=["business"],
                condition=Q(status__in=("REQUESTED", "APPROVED")),
                name="one_open_withdrawal_per_business",
            ),
        )

    @property
    def account_number(self):
        """The full number. Only for admin payout screens, never for vendor responses."""
        return decrypt(self.payout_account_encrypted)

    @property
    def masked_account(self):
        return f"****{self.payout_last_digits}"

    def __str__(self):
        return f"Withdrawal #{self.pk} {self.amount} ({self.status})"
