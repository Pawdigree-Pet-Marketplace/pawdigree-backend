import re

from django.db import transaction
from rest_framework import serializers

from audit.services import record as record_audit

from .models import PayoutMethod

MOBILE_NETWORKS = ("MTN", "AIRTEL")
MAX_PAYOUT_METHODS = 5
PHONE_RE = re.compile(r"\+?\d{9,15}")
BANK_ACCOUNT_RE = re.compile(r"\d{6,20}")


class PayoutMethodSerializer(serializers.ModelSerializer):
    """A saved payout method. The full number is accepted but never returned."""

    account_number = serializers.CharField(write_only=True, required=False)
    masked_account = serializers.CharField(read_only=True)

    class Meta:
        model = PayoutMethod
        fields = (
            "id",
            "kind",
            "provider",
            "account_name",
            "account_number",
            "masked_account",
            "is_default",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "masked_account", "created_at", "updated_at")

    def validate(self, attrs):
        instance = self.instance
        kind = attrs.get("kind", instance.kind if instance else None)
        provider = attrs.get("provider", instance.provider if instance else "")
        number = attrs.get("account_number")
        errors = {}

        if number is not None:
            number = "".join(number.split())
            attrs["account_number"] = number
        if instance is None and not number:
            errors["account_number"] = "This field is required."
        if instance and "kind" in attrs and attrs["kind"] != instance.kind and not number:
            errors["account_number"] = "Enter the new account number when you change the type."

        if kind == PayoutMethod.Kind.MOBILE_MONEY:
            provider = provider.strip().upper()
            attrs["provider"] = provider
            if provider not in MOBILE_NETWORKS:
                errors["provider"] = f"Choose one of: {', '.join(MOBILE_NETWORKS)}."
            if number and not PHONE_RE.fullmatch(number):
                errors["account_number"] = "Enter a valid mobile money number."
        elif kind == PayoutMethod.Kind.BANK:
            if number and not BANK_ACCOUNT_RE.fullmatch(number):
                errors["account_number"] = "Enter a valid bank account number (digits only)."

        if instance and instance.is_default and attrs.get("is_default") is False:
            errors["is_default"] = "Choose another method as the default instead."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def create(self, validated_data):
        vendor = self.context["request"].user
        number = validated_data.pop("account_number")
        wants_default = validated_data.pop("is_default", False)

        with transaction.atomic():
            existing = PayoutMethod.objects.filter(vendor=vendor)
            if existing.count() >= MAX_PAYOUT_METHODS:
                raise serializers.ValidationError(
                    f"You can save at most {MAX_PAYOUT_METHODS} payout methods."
                )
            make_default = wants_default or not existing.exists()
            if make_default:
                existing.update(is_default=False)

            method = PayoutMethod(vendor=vendor, is_default=make_default, **validated_data)
            method.set_account_number(number)
            method.save()
            record_audit(
                actor=vendor,
                action="payout_method.created",
                target=method,
                details={"kind": method.kind, "provider": method.provider},
            )
        return method

    def update(self, instance, validated_data):
        number = validated_data.pop("account_number", None)
        make_default = validated_data.pop("is_default", None)
        changed = sorted(validated_data)

        with transaction.atomic():
            for name, value in validated_data.items():
                setattr(instance, name, value)
            if number:
                instance.set_account_number(number)
            if make_default:
                PayoutMethod.objects.filter(vendor=instance.vendor).exclude(
                    pk=instance.pk
                ).update(is_default=False)
                instance.is_default = True
                changed.append("is_default")
            instance.save()
            record_audit(
                actor=self.context["request"].user,
                action="payout_method.updated",
                target=instance,
                details={"fields": changed, "number_changed": bool(number)},
            )
        return instance
