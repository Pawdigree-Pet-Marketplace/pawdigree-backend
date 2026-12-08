import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from accounts.models import User
from common.models import TimeStampedModel

CUSTOMER_CATEGORIES = (
    "ACCOUNT_PROFILE",
    "PET_ADOPTION",
    "PET_SALES",
    "MERCHANDISE_ORDERS",
    "PAYMENTS_REFUNDS",
    "SERVICE_BOOKINGS",
    "GENERAL_ENQUIRIES",
    "TECHNICAL_ISSUES",
    "OTHER",
)
VENDOR_CATEGORIES = (
    "ACCOUNT_VERIFICATION",
    "PET_LISTINGS",
    "MERCHANDISE_ORDERS",
    "PAYMENTS_EARNINGS",
    "SERVICES_AVAILABILITY",
    "GENERAL_ENQUIRIES",
    "TECHNICAL_ISSUES",
    "OTHER",
)


class SupportRequestQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if "requester_type" in kwargs:
            raise ValidationError({
                "requester_type": "Requester type cannot be changed after creation."
            })
        return super().update(**kwargs)

    def bulk_update(self, objs, fields, batch_size=None):
        if "requester_type" in fields:
            raise ValidationError({
                "requester_type": "Requester type cannot be changed after creation."
            })
        return super().bulk_update(objs, fields, batch_size=batch_size)


class SupportRequest(TimeStampedModel):
    class RequesterType(models.TextChoices):
        CUSTOMER = "CUSTOMER", "Customer"
        VENDOR = "VENDOR", "Vendor"

    class Category(models.TextChoices):
        ACCOUNT_PROFILE = "ACCOUNT_PROFILE", "Account/profile"
        PET_ADOPTION = "PET_ADOPTION", "Pet adoption"
        PET_SALES = "PET_SALES", "Pet sales"
        MERCHANDISE_ORDERS = "MERCHANDISE_ORDERS", "Merchandise/orders"
        PAYMENTS_REFUNDS = "PAYMENTS_REFUNDS", "Payments/refunds"
        SERVICE_BOOKINGS = "SERVICE_BOOKINGS", "Service bookings"
        GENERAL_ENQUIRIES = "GENERAL_ENQUIRIES", "General enquiries"
        TECHNICAL_ISSUES = "TECHNICAL_ISSUES", "Technical issues"
        ACCOUNT_VERIFICATION = "ACCOUNT_VERIFICATION", "Account verification"
        PET_LISTINGS = "PET_LISTINGS", "Pet listings"
        PAYMENTS_EARNINGS = "PAYMENTS_EARNINGS", "Payments/earnings"
        SERVICES_AVAILABILITY = "SERVICES_AVAILABILITY", "Services/availability"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        RESOLVED = "RESOLVED", "Resolved"
        CLOSED = "CLOSED", "Closed"

    request_id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    ticket_reference = models.CharField(
        max_length=10,
        unique=True,
        editable=False,
    )
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="support_requests",
    )
    requester_type = models.CharField(
        max_length=10,
        choices=RequesterType.choices,
        editable=False,
    )
    category = models.CharField(max_length=32, choices=Category.choices)
    subject = models.CharField(max_length=150)
    description = models.TextField(max_length=3000)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_support_requests",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    objects = models.Manager.from_queryset(SupportRequestQuerySet)()

    class Meta:
        ordering = ("-updated_at", "-created_at")
        constraints = (
            models.CheckConstraint(
                condition=(
                    Q(
                        requester_type="CUSTOMER",
                        category__in=CUSTOMER_CATEGORIES,
                    )
                    | Q(
                        requester_type="VENDOR",
                        category__in=VENDOR_CATEGORIES,
                    )
                ),
                name="support_category_matches_requester",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=("OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED")
                ),
                name="support_request_valid_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status__in=("OPEN", "IN_PROGRESS"),
                        resolved_at__isnull=True,
                        closed_at__isnull=True,
                    )
                    | Q(
                        status="RESOLVED",
                        resolved_at__isnull=False,
                        closed_at__isnull=True,
                    )
                    | Q(
                        status="CLOSED",
                        resolved_at__isnull=False,
                        closed_at__isnull=False,
                    )
                ),
                name="support_request_lifecycle_timestamps",
            ),
        )
        indexes = (
            models.Index(
                fields=("status", "updated_at"),
                name="support_req_status_upd_idx",
            ),
            models.Index(
                fields=("requester_type", "status", "updated_at"),
                name="support_req_type_status_idx",
            ),
            models.Index(
                fields=("assigned_to", "status", "updated_at"),
                name="support_req_assign_status_idx",
            ),
            models.Index(
                fields=("requester", "created_at"),
                name="support_req_requester_idx",
            ),
            models.Index(
                fields=("category", "status"),
                name="support_req_category_idx",
            ),
        )

    def clean(self):
        super().clean()
        errors = {}
        expected_role = {
            self.RequesterType.CUSTOMER: User.Role.CUSTOMER,
            self.RequesterType.VENDOR: User.Role.VENDOR,
        }.get(self.requester_type)
        if self._state.adding and self.requester_id and expected_role:
            if self.requester.role != expected_role:
                errors["requester_type"] = (
                    "Requester type must match the requester's account role."
                )

        valid_categories = {
            self.RequesterType.CUSTOMER: CUSTOMER_CATEGORIES,
            self.RequesterType.VENDOR: VENDOR_CATEGORIES,
        }.get(self.requester_type, ())
        if self.category and self.category not in valid_categories:
            errors["category"] = (
                "Category must be valid for the requester's account type."
            )

        if self.assigned_to_id:
            if self.assigned_to.role not in (
                User.Role.ADMIN,
                User.Role.SYSTEM_ADMIN,
            ):
                errors["assigned_to"] = "Assignee must be an administrator."
            elif (
                not self.assigned_to.is_active
                or self.assigned_to.status != User.AccountStatus.ACTIVE
            ):
                errors["assigned_to"] = "Assignee must be an active administrator."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            stored_requester_type = (
                type(self).objects.filter(pk=self.pk)
                .values_list("requester_type", flat=True)
                .first()
            )
            if (
                stored_requester_type is not None
                and self.requester_type != stored_requester_type
            ):
                raise ValidationError({
                    "requester_type": (
                        "Requester type cannot be changed after creation."
                    )
                })
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.ticket_reference


class AppendOnlySupportMessageQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Support messages are append-only.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("Support messages are append-only.")

    def delete(self):
        raise ValidationError("Support messages are append-only.")


class SupportMessage(models.Model):
    message_id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    support_request = models.ForeignKey(
        SupportRequest,
        on_delete=models.PROTECT,
        related_name="messages",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="support_messages",
    )
    body = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = models.Manager.from_queryset(AppendOnlySupportMessageQuerySet)()

    class Meta:
        ordering = ("created_at", "message_id")
        indexes = (
            models.Index(
                fields=("support_request", "created_at"),
                name="support_msg_req_created_idx",
            ),
        )

    def __str__(self):
        return f"Message {self.message_id} on {self.support_request_id}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Support messages are append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Support messages are append-only.")


def support_attachment_upload_path(instance, filename):
    suffix = Path(filename).suffix.lower()
    return f"support_attachments/{uuid.uuid4().hex}{suffix}"


class SupportAttachment(models.Model):
    attachment_id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    support_request = models.ForeignKey(
        SupportRequest,
        on_delete=models.PROTECT,
        related_name="attachments",
    )
    message = models.ForeignKey(
        SupportMessage,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="attachments",
    )
    file = models.FileField(upload_to=support_attachment_upload_path)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_support_attachments",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        if (
            self.message_id
            and self.support_request_id
            and self.message.support_request_id != self.support_request_id
        ):
            raise ValidationError({"message": "Message must belong to this request."})

    def __str__(self):
        return f"Attachment {self.attachment_id} on {self.support_request_id}"
