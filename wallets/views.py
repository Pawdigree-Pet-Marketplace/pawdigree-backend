from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from businesses.models import Business
from common.permissions import IsVendor

from .models import WalletEntry
from .serializers import (
    WalletBalanceSerializer,
    WalletBusinessFilterSerializer,
    WalletEntrySerializer,
    WalletTransactionFilterSerializer,
)
from .services import wallet_balances, wallet_entries


class WalletPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


def vendor_business(vendor, business_id):
    """The vendor's own business for a filter, or None for the combined wallet."""
    if business_id is None:
        return None
    business = Business.objects.filter(pk=business_id, vendor=vendor).first()
    if business is None:
        raise NotFound("Business not found.")
    return business


@extend_schema(
    tags=["wallet"],
    summary="My wallet balances (vendors)",
    description=(
        "Pending, available and lifetime figures worked out from the wallet "
        "ledger. Without a filter this covers all the vendor's businesses. "
        "Add ?business=<id> for one business."
    ),
    parameters=[WalletBusinessFilterSerializer],
    responses=WalletBalanceSerializer,
)
class VendorWalletView(APIView):
    permission_classes = (IsAuthenticated, IsVendor)

    def get(self, request):
        filters = WalletBusinessFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        business = vendor_business(
            request.user, filters.validated_data.get("business")
        )

        balances = wallet_balances(request.user, business)
        balances["currency"] = settings.PAYMENT_CURRENCY
        balances["business"] = business.pk if business else None
        return Response(WalletBalanceSerializer(balances).data)


@extend_schema(
    tags=["wallet"],
    summary="My wallet history (vendors)",
    description=(
        "Every earning, deduction and withdrawal, newest first. Filters: "
        "business, entry_type and status."
    ),
    parameters=[WalletTransactionFilterSerializer],
)
class VendorWalletTransactionListView(generics.ListAPIView):
    serializer_class = WalletEntrySerializer
    permission_classes = (IsAuthenticated, IsVendor)
    pagination_class = WalletPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return WalletEntry.objects.none()

        filters = WalletTransactionFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        data = filters.validated_data

        business = vendor_business(self.request.user, data.get("business"))
        entries = wallet_entries(self.request.user, business).select_related(
            "business", "vendor_order"
        )
        if "entry_type" in data:
            entries = entries.filter(entry_type=data["entry_type"])
        if "status" in data:
            entries = entries.filter(status=data["status"])
        return entries
