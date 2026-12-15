from rest_framework import serializers

from services.views import public_services

from .availability import booking_tz
from .models import Booking
from .pet_serializers import PetDetailsSerializer

MAX_SLOTS = 20
MAX_DAYS = 7
MAX_NOTE_WORDS = 300
MAX_NOTE_CHARACTERS = 3000


class BulkSlotSerializer(serializers.Serializer):
    start_at = serializers.DateTimeField()


class BulkBookingCreateSerializer(PetDetailsSerializer):
    service = serializers.PrimaryKeyRelatedField(queryset=public_services())
    notes = serializers.CharField(required=False, allow_blank=True)
    payment_method = serializers.ChoiceField(
        choices=Booking.PaymentMethod.choices,
        required=False,
        default=Booking.PaymentMethod.AT_VISIT,
    )
    slots = BulkSlotSerializer(many=True)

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

    def validate_notes(self, value):
        words = len(value.split())
        if words > MAX_NOTE_WORDS:
            raise serializers.ValidationError(
                f"Notes must be {MAX_NOTE_WORDS} words or fewer (you wrote {words})."
            )
        if len(value) > MAX_NOTE_CHARACTERS:
            raise serializers.ValidationError(
                f"Notes must be {MAX_NOTE_CHARACTERS:,} characters or fewer."
            )
        return value

    def validate_slots(self, value):
        if not value:
            raise serializers.ValidationError("Choose at least one time.")
        if len(value) > MAX_SLOTS:
            raise serializers.ValidationError(
                f"You can book up to {MAX_SLOTS} times in one request."
            )
        days = {slot["start_at"].astimezone(booking_tz()).date() for slot in value}
        if len(days) > MAX_DAYS:
            raise serializers.ValidationError(
                f"You can book up to {MAX_DAYS} different days in one request."
            )
        return value


class BulkServiceSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="pk")
    name = serializers.CharField()
    duration = serializers.IntegerField()


class BulkBookingItemSerializer(serializers.ModelSerializer):
    start_at = serializers.SerializerMethodField()
    end_at = serializers.SerializerMethodField()
    price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Booking
        fields = ("booking_id", "start_at", "end_at", "status", "price")
        read_only_fields = fields

    def get_start_at(self, obj) -> str:
        return obj.start_at.astimezone(booking_tz()).isoformat()

    def get_end_at(self, obj) -> str:
        return obj.end_at.astimezone(booking_tz()).isoformat()


class BulkBookingResultSerializer(serializers.Serializer):
    group_id = serializers.UUIDField()
    service = BulkServiceSerializer()
    slot_count = serializers.IntegerField()
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    total_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    bookings = BulkBookingItemSerializer(many=True)
