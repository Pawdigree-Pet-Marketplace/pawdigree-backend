from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from audit.services import record as record_audit
from common.permissions import IsVendor

from .models import PayoutMethod
from .payout_serializers import PayoutMethodSerializer


class VendorPayoutMethodMixin:
    serializer_class = PayoutMethodSerializer
    permission_classes = (IsAuthenticated, IsVendor)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PayoutMethod.objects.none()
        return PayoutMethod.objects.filter(vendor=self.request.user)


@extend_schema(tags=["wallet"], summary="My payout methods (vendors)")
class PayoutMethodListCreateView(VendorPayoutMethodMixin, generics.ListCreateAPIView):
    pagination_class = None


@extend_schema(tags=["wallet"], summary="One of my payout methods (vendors)")
class PayoutMethodDetailView(
    VendorPayoutMethodMixin, generics.RetrieveUpdateDestroyAPIView
):
    def perform_destroy(self, instance):
        with transaction.atomic():
            record_audit(
                actor=self.request.user,
                action="payout_method.deleted",
                target=instance,
                details={"kind": instance.kind, "provider": instance.provider},
            )
            was_default = instance.is_default
            instance.delete()
            if was_default:
                newest = self.get_queryset().order_by("-created_at", "-id").first()
                if newest:
                    newest.is_default = True
                    newest.save(update_fields=["is_default", "updated_at"])
