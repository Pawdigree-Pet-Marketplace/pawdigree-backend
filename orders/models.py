from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel


class Order(TimeStampedModel):
    """A customer's checkout, which may contain products from multiple businesses.

    The status here is the payment state of the whole checkout. What the
    vendors do afterwards is tracked on each VendorOrder.
    """

    class Status(models.TextChoices):
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pending payment"
        PAID = "PAID", "Paid"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
        limit_choices_to={"role": "CUSTOMER"},
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING_PAYMENT,
    )
    items_subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    # The end of the payment window. After this time an unpaid order is
    # expired and its stock goes back.
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)

    # Shipping and contact details given at checkout. The checkout
    # serializer makes them required.
    shipping_name = models.CharField(max_length=150, blank=True, default="")
    shipping_phone = models.CharField(max_length=20, blank=True, default="")
    shipping_address = models.CharField(max_length=255, blank=True, default="")
    shipping_city_district = models.CharField(max_length=100, blank=True, default="")
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"Order #{self.pk} - {self.customer}"


class VendorOrder(TimeStampedModel):
    """A business's independently fulfillable portion of a customer's order."""

    class Status(models.TextChoices):
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pending payment"
        PAID = "PAID", "Paid"
        PROCESSING = "PROCESSING", "Processing"
        SHIPPED = "SHIPPED", "Shipped"
        DELIVERED = "DELIVERED", "Delivered"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    class RefundStatus(models.TextChoices):
        NONE = "NONE", "No refund"
        REQUIRED = "REQUIRED", "Refund required"
        REFUNDED = "REFUNDED", "Refunded"

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="vendor_orders",
    )
    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.PROTECT,
        related_name="vendor_orders",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING_PAYMENT,
    )
    refund_status = models.CharField(
        max_length=10,
        choices=RefundStatus.choices,
        default=RefundStatus.NONE,
    )
    refund_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cancelled_vendor_orders",
    )
    cancel_reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("created_at",)
        constraints = (
            models.UniqueConstraint(
                fields=("order", "business"),
                name="unique_order_business",
            ),
        )

    def __str__(self):
        return f"Order #{self.order_id} - {self.business.name}"


class OrderItem(TimeStampedModel):
    """A product and its purchased quantity and price within a vendor order."""

    vendor_order = models.ForeignKey(
        VendorOrder,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.PROTECT,
        related_name="order_items",
        null=True,
        blank=True,
    )
    pet = models.ForeignKey(
        "pets.Pet",
        on_delete=models.PROTECT,
        related_name="order_items",
        null=True,
        blank=True,
    )
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    class Meta:
        ordering = ("created_at",)
        constraints = (
            models.UniqueConstraint(
                fields=("vendor_order", "product"),
                name="unique_product_per_vendor_order",
            ),
            models.UniqueConstraint(
                fields=("vendor_order", "pet"),
                name="unique_pet_per_vendor_order",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="order_item_quantity_gte_1",
            ),
            models.CheckConstraint(
                condition=(
                    Q(product__isnull=False, pet__isnull=True)
                    | Q(product__isnull=True, pet__isnull=False)
                ),
                name="order_item_product_xor_pet",
            ),
            models.CheckConstraint(
                condition=Q(pet__isnull=True) | Q(quantity=1),
                name="order_item_pet_quantity_is_one",
            ),
        )

    @property
    def subtotal(self):
        return self.unit_price * self.quantity

    @property
    def item_name(self):
        return self.pet.name if self.pet_id else self.product.name

    @property
    def item_type(self):
        return "pet" if self.pet_id else "product"

    def __str__(self):
        return (
            f"{self.item_name} x {self.quantity} "
            f"(Vendor order #{self.vendor_order_id})"
        )

class VendorOrderStatusEvent(TimeStampedModel):
    """One step in a vendor order's life, kept so customers can see a timeline."""

    vendor_order = models.ForeignKey(
        VendorOrder,
        on_delete=models.CASCADE,
        related_name="status_events",
    )
    from_status = models.CharField(max_length=20, blank=True, default="")
    to_status = models.CharField(max_length=20, choices=VendorOrder.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ("created_at", "id")

    def __str__(self):
        return f"{self.vendor_order_id}: {self.from_status or '-'} -> {self.to_status}"


class RefundSettings(TimeStampedModel):
    """The rules for refund requests after delivery. One row, edited in admin."""

    return_window_days = models.PositiveSmallIntegerField(
        default=7,
        help_text=(
            "Days after delivery that a customer can ask for a refund. "
            "0 turns refund requests off. Placeholder until the policy is set."
        ),
    )
    allow_pet_refunds = models.BooleanField(
        default=False,
        help_text=(
            "Let customers ask for a refund on an order that contains a pet. "
            "Placeholder until the policy is set."
        ),
    )

    class Meta:
        verbose_name_plural = "refund settings"

    def save(self, *args, **kwargs):
        # Always the one row. Keep its creation time when it already exists.
        self.pk = 1
        created_at = (
            RefundSettings.objects.filter(pk=1)
            .values_list("created_at", flat=True)
            .first()
        )
        if created_at:
            self.created_at = created_at
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        row, _ = cls.objects.get_or_create(pk=1)
        return row

    def __str__(self):
        return "Refund settings"


class RefundRequest(TimeStampedModel):
    """A customer's request for money back on a delivered vendor order.

    A request moves no money. Only a refund that has been paid back and
    recorded (PROCESSED) changes the vendor's wallet.
    """

    class Reason(models.TextChoices):
        DAMAGED = "DAMAGED", "Damaged"
        WRONG_ITEM = "WRONG_ITEM", "Wrong item"
        DEFECTIVE = "DEFECTIVE", "Defective"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        PROCESSED = "PROCESSED", "Processed"

    vendor_order = models.ForeignKey(
        VendorOrder,
        on_delete=models.PROTECT,
        related_name="refund_requests",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="refund_requests",
    )
    reason = models.CharField(max_length=12, choices=Reason.choices)
    description = models.TextField()
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.REQUESTED,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default="")
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    processed_at = models.DateTimeField(null=True, blank=True)
    # The gateway's reference for the money paid back, recorded by the admin.
    gateway_reference = models.CharField(
        max_length=100, unique=True, null=True, blank=True
    )

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = (models.Index(fields=["customer", "status"]),)
        constraints = (
            models.UniqueConstraint(
                fields=["vendor_order"],
                condition=Q(status__in=("REQUESTED", "APPROVED")),
                name="one_open_refund_request_per_vendor_order",
            ),
        )

    def __str__(self):
        return f"Refund request #{self.pk} {self.amount} ({self.status})"
