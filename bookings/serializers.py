from datetime import datetime

from rest_framework import serializers

from services.views import public_services

from .availability import booking_tz
from .models import Booking
from .pet_serializers import PET_FIELDS, PetDetailsSerializer


class FreeTimesQuerySerializer(serializers.Serializer):
    date = serializers.DateField()

    def validate_date(self, value):
        today = datetime.now(booking_tz()).date()
        if value < today:
            raise serializers.ValidationError("Date can't be in the past.")
        return value


class FreeTimesSerializer(serializers.Serializer):
    service_id = serializers.IntegerField()
    date = serializers.DateField()
    duration = serializers.IntegerField()
    times = serializers.ListField(child=serializers.CharField())
    pending_times = serializers.ListField(child=serializers.CharField())

class BookingCreateSerializer(PetDetailsSerializer):
    service = serializers.PrimaryKeyRelatedField(queryset=public_services())
    start_at = serializers.DateTimeField()
    notes = serializers.CharField(required=False, allow_blank=True)
    payment_method = serializers.ChoiceField(
        choices=Booking.PaymentMethod.choices,
        required=False,
        default=Booking.PaymentMethod.AT_VISIT,
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if (
            attrs["payment_method"] == Booking.PaymentMethod.ONLINE
            and not attrs["service"].allow_online_payment
        ):
            raise serializers.ValidationError(
                {"payment_method": "Online payment is not available for this service."}
            )
        return attrs


class BookingSerializer(serializers.ModelSerializer):
    service_name = serializers.CharField(source="service.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    business_id = serializers.CharField(source="service.business.pk", read_only=True)
    business_name = serializers.CharField(
        source="service.business.name", read_only=True
    )
    can_pay = serializers.BooleanField(read_only=True)

    class Meta:
        model = Booking
        fields = (
            "booking_id",
            "group_id",
            "service",
            "service_name",
            "business_id",
            "business_name",
            "start_at",
            "end_at",
            "status",
            "status_display",
            "accepted_at",
            "price",
            "payment_method",
            "payment_status",
            "payment_due_at",
            "can_pay",
            "notes",
            *PET_FIELDS,
            "decision_reason",
            "created_at",
        )
        read_only_fields = fields


class VendorBookingSerializer(serializers.ModelSerializer):
    """Booking details vendors need to identify and manage their customers."""

    customer_id = serializers.IntegerField(source="customer.pk", read_only=True)
    customer_name = serializers.SerializerMethodField()
    service_id = serializers.IntegerField(read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)
    business_id = serializers.CharField(source="service.business.pk", read_only=True)
    business_name = serializers.CharField(
        source="service.business.name", read_only=True
    )
    can_pay = serializers.BooleanField(read_only=True)

    class Meta:
        model = Booking
        fields = (
            "booking_id",
            "group_id",
            "customer_id",
            "customer_name",
            "service_id",
            "service_name",
            "business_id",
            "business_name",
            "start_at",
            "end_at",
            "status",
            "accepted_at",
            "price",
            "payment_method",
            "payment_status",
            "payment_due_at",
            "can_pay",
            "notes",
            *PET_FIELDS,
            "decision_reason",
            "created_at",
        )
        read_only_fields = fields

    def get_customer_name(self, obj) -> str:
        full_name = obj.customer.get_full_name().strip()
        return full_name or obj.customer.username


class VendorBookingStatusSerializer(serializers.Serializer):
    """Validate a vendor's requested booking status transition."""

    status = serializers.ChoiceField(
        choices=(
            (Booking.Status.ACCEPTED, "Accepted"),
            (Booking.Status.DECLINED, "Declined"),
            (Booking.Status.COMPLETED, "Completed"),
        )
    )
    decision_reason = serializers.CharField(
        required=False, allow_blank=True, trim_whitespace=True
    )

    def validate(self, attrs):
        if (
            attrs["status"] == Booking.Status.DECLINED
            and not attrs.get("decision_reason", "").strip()
        ):
            raise serializers.ValidationError(
                {"decision_reason": "A reason is required when declining a booking."}
            )
        return attrs


class BookingRescheduleSerializer(serializers.Serializer):
    start_at = serializers.DateTimeField()


class AdminBookingSerializer(serializers.ModelSerializer):
    """Full booking detail for administrator views."""

    customer_id = serializers.IntegerField(source="customer.pk", read_only=True)
    customer_name = serializers.SerializerMethodField()
    service_id = serializers.IntegerField(source="service.pk", read_only=True)
    service_name = serializers.CharField(source="service.name", read_only=True)
    business_id = serializers.SerializerMethodField()
    business_name = serializers.CharField(
        source="service.business.name", read_only=True
    )
    vendor_id = serializers.IntegerField(
        source="service.business.vendor.pk", read_only=True
    )
    vendor_name = serializers.SerializerMethodField()
    can_pay = serializers.BooleanField(read_only=True)

    class Meta:
        model = Booking
        fields = (
            "booking_id",
            "group_id",
            "customer_id",
            "customer_name",
            "service_id",
            "service_name",
            "business_id",
            "business_name",
            "vendor_id",
            "vendor_name",
            "start_at",
            "end_at",
            "status",
            "accepted_at",
            "price",
            "payment_method",
            "payment_status",
            "payment_due_at",
            "can_pay",
            "notes",
            *PET_FIELDS,
            "decision_reason",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_customer_name(self, obj) -> str:
        full_name = obj.customer.get_full_name().strip()
        return full_name or obj.customer.username

    def get_business_id(self, obj) -> str:
        return str(obj.service.business.pk)

    def get_vendor_name(self, obj) -> str:
        vendor = obj.service.business.vendor
        full_name = vendor.get_full_name().strip()
        return full_name or vendor.username


class AdminBookingStatusSerializer(serializers.Serializer):
    """Validate an administrator's requested booking status transition."""

    status = serializers.ChoiceField(
        choices=(
            (Booking.Status.ACCEPTED, "Accepted"),
            (Booking.Status.DECLINED, "Declined"),
            (Booking.Status.COMPLETED, "Completed"),
            (Booking.Status.CANCELLED, "Cancelled"),
        )
    )
    reason = serializers.CharField(
        required=False, allow_blank=True, trim_whitespace=True, default=""
    )

    def validate(self, attrs):
        status = attrs["status"]
        reason = attrs.get("reason", "").strip()
        if status == Booking.Status.DECLINED and not reason:
            raise serializers.ValidationError(
                {"reason": "A reason is required when declining a booking."}
            )
        if status == Booking.Status.CANCELLED and not reason:
            raise serializers.ValidationError(
                {"reason": "A reason is required when an administrator cancels a booking."}
            )
        return attrs

