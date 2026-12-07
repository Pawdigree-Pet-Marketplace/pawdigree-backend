from rest_framework import serializers

from .models import Booking

# The same limits as booking notes.
MAX_SYMPTOM_WORDS = 300
MAX_SYMPTOM_CHARACTERS = 3000

PET_FIELDS = (
    "pet_type",
    "pet_name",
    "pet_breed",
    "pet_age_months",
    "symptoms",
)


def pet_details(data):
    """The pet fields of validated booking data, ready to save on a booking."""
    return {name: data[name] for name in PET_FIELDS}


class PetDetailsSerializer(serializers.Serializer):
    """Pet fields shared by the single and bulk booking create serializers.

    The subclass must declare a `service` field. Everything is checked
    before any time slot is locked or created.
    """

    # False: a request that sends no pet field at all is still accepted.
    pet_required = True

    pet_type = serializers.ChoiceField(
        choices=Booking.PetType.choices, required=False, allow_blank=True
    )
    pet_name = serializers.CharField(required=False, allow_blank=True, max_length=60)
    pet_breed = serializers.CharField(required=False, allow_blank=True, max_length=80)
    pet_age_months = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=600
    )
    symptoms = serializers.CharField(required=False, allow_blank=True)

    def validate_symptoms(self, value):
        words = len(value.split())
        if words > MAX_SYMPTOM_WORDS:
            raise serializers.ValidationError(
                f"Symptoms must be {MAX_SYMPTOM_WORDS} words or fewer "
                f"(you wrote {words})."
            )
        if len(value) > MAX_SYMPTOM_CHARACTERS:
            raise serializers.ValidationError(
                f"Symptoms must be {MAX_SYMPTOM_CHARACTERS:,} characters or fewer."
            )
        return value

    def validate(self, attrs):
        service = attrs["service"]
        needs_symptoms = bool(
            service.category_id and service.category.requires_health_details
        )
        sent_any = any(name in self.initial_data for name in PET_FIELDS)

        if self.pet_required or sent_any:
            errors = {}
            if not attrs.get("pet_type"):
                errors["pet_type"] = ["This field is required."]
            if attrs.get("pet_age_months") is None:
                errors["pet_age_months"] = ["This field is required."]
            if needs_symptoms and not attrs.get("symptoms", "").strip():
                errors["symptoms"] = [
                    "Describe the signs and symptoms for this service."
                ]
            if errors:
                raise serializers.ValidationError(errors)

        attrs.setdefault("pet_type", "")
        attrs.setdefault("pet_name", "")
        attrs.setdefault("pet_breed", "")
        attrs.setdefault("pet_age_months", None)
        attrs.setdefault("symptoms", "")
        if not needs_symptoms:
            attrs["symptoms"] = ""
        return attrs
