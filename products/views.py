from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import generics, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import SAFE_METHODS, AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from audit.services import record as record_audit
from businesses.models import Business
from common.bulk_csv import csv_template_response, read_bulk_csv
from common.permissions import ADMIN_ROLES, IsAdmin, IsVendor

from .models import Product
from .notifications import notify_listing_approved, notify_listing_rejected
from .performance import with_business_performance, with_product_performance
from .serializers import (
    BusinessPerformanceSerializer,
    PerformanceQuerySerializer,
    ProductImageUploadSerializer,
    ProductPerformanceSerializer,
    ProductRejectSerializer,
    ProductSerializer,
    PublicProductDetailSerializer,
    PublicProductSerializer,
    VendorProductSerializer,
)

MAX_PRODUCT_IMAGES = 5


class ProductPermission(BasePermission):
    """Allow public reads and vendor/admin product management."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True

        user = getattr(request, "user", None)
        return bool(
            user
            and user.is_authenticated
            and user.role in (*ADMIN_ROLES, User.Role.VENDOR)
        )


class ProductQuerysetMixin:
    """Filter products based on user role and ownership."""

    def get_queryset(self):
        queryset = Product.objects.select_related(
            "business",
            "category",
        ).prefetch_related("images")
        user = self.request.user
        user_role = getattr(user, "role", None)
        if user_role in ADMIN_ROLES:
            return queryset.order_by("-created_at", "-pk")
        if user_role == User.Role.VENDOR:
            return queryset.filter(business__vendor=user)

        return public_products()


class ProductListCreateView(
    ProductQuerysetMixin,
    generics.ListCreateAPIView,
):
    """List products or create products for vendors and administrators."""

    serializer_class = ProductSerializer
    permission_classes = (ProductPermission,)

    def get_serializer_class(self):
        user_role = getattr(self.request.user, "role", None)
        if user_role == User.Role.VENDOR:
            return VendorProductSerializer
        return ProductSerializer


class ProductDetailView(
    ProductQuerysetMixin,
    generics.RetrieveUpdateDestroyAPIView,
):
    """Retrieve, update, or deactivate a product."""

    serializer_class = ProductSerializer
    permission_classes = (ProductPermission,)

    def get_serializer_class(self):
        user_role = getattr(self.request.user, "role", None)
        if user_role == User.Role.VENDOR:
            return VendorProductSerializer
        return ProductSerializer

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


def get_manageable_product(request, product_pk):
    """Return a product the user may manage: a vendor's own, or any for admins."""
    products = Product.objects.all()
    if request.user.role == User.Role.VENDOR:
        products = products.filter(business__vendor=request.user)

    return get_object_or_404(products, pk=product_pk)


class ProductImageCreateView(generics.CreateAPIView):
    """Add an image to a product. The first image is the main image."""

    serializer_class = ProductImageUploadSerializer
    permission_classes = (ProductPermission,)
    parser_classes = (MultiPartParser, FormParser)

    def perform_create(self, serializer):
        product = get_manageable_product(
            self.request,
            self.kwargs["product_pk"],
        )
        if product.images.count() >= MAX_PRODUCT_IMAGES:
            raise ValidationError(
                {
                    "image": (
                        f"A product can have at most {MAX_PRODUCT_IMAGES} images."
                    )
                }
            )

        serializer.save(product=product)
        if self.request.user.role == User.Role.VENDOR:
            product.send_back_for_review()


class ProductImageDeleteView(generics.DestroyAPIView):
    """Remove one image from a product."""

    serializer_class = ProductImageUploadSerializer
    permission_classes = (ProductPermission,)

    def get_object(self):
        product = get_manageable_product(
            self.request,
            self.kwargs["product_pk"],
        )
        return get_object_or_404(product.images, pk=self.kwargs["pk"])

    def perform_destroy(self, instance):
        product = instance.product
        instance.delete()
        if self.request.user.role == User.Role.VENDOR:
            product.send_back_for_review()


def public_products():
    """Products a customer is allowed to see, ready for the public pages."""
    return (
        Product.objects.publicly_visible()
        .select_related("business", "category")
        .prefetch_related("images")
    )


class PublicProductPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 50


SORT_OPTIONS = {
    "newest": ("-created_at", "-id"),
    "price_asc": ("price", "id"),
    "price_desc": ("-price", "-id"),
}


class PublicProductListView(generics.ListAPIView):
    """Browse merchandise: open to everyone, newest first by default.

    Query params: search, category, business, business_name, price_min,
    price_max,
    in_stock=true, sort=newest|price_asc|price_desc.
    """

    serializer_class = PublicProductSerializer
    permission_classes = (AllowAny,)
    authentication_classes = ()
    pagination_class = PublicProductPagination

    def get_decimal_param(self, name):
        value = self.request.query_params.get(name)
        if not value:
            return None

        try:
            number = Decimal(value)
        except InvalidOperation:
            number = None

        if number is None or not number.is_finite():
            raise serializers.ValidationError({name: "Enter a valid number."})

        return number

    def get_queryset(self):
        params = self.request.query_params
        queryset = public_products()

        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(description__icontains=search)
            )

        category = params.get("category")
        if category:
            if not category.isdigit():
                raise serializers.ValidationError(
                    {"category": "Enter a valid category id."}
                )
            queryset = queryset.filter(category_id=int(category))

        business = params.get("business", "").strip()
        if business:
            try:
                business_id = UUID(business)
            except ValueError:
                raise serializers.ValidationError(
                    {"business": "Enter a valid business id."}
                )
            queryset = queryset.filter(business_id=business_id)

        business_name = params.get("business_name", "").strip()
        if business_name:
            queryset = queryset.filter(business__name__icontains=business_name)

        price_min = self.get_decimal_param("price_min")
        if price_min is not None:
            queryset = queryset.filter(price__gte=price_min)

        price_max = self.get_decimal_param("price_max")
        if price_max is not None:
            queryset = queryset.filter(price__lte=price_max)

        if params.get("in_stock", "").lower() == "true":
            queryset = queryset.filter(stock_quantity__gt=0)

        sort = params.get("sort", "newest")
        if sort not in SORT_OPTIONS:
            raise serializers.ValidationError(
                {"sort": "Choose newest, price_asc or price_desc."}
            )

        return queryset.order_by(*SORT_OPTIONS[sort])


class PublicProductDetailView(generics.RetrieveAPIView):
    """One product page: open to everyone, same visibility rules as the list."""

    serializer_class = PublicProductDetailSerializer
    permission_classes = (AllowAny,)
    authentication_classes = ()

    def get_queryset(self):
        return public_products()


@extend_schema(
    tags=["products"],
    summary="List products waiting for review (administrators)",
    description="Active products that are neither approved nor rejected, oldest first.",
)
class AdminPendingProductListView(generics.ListAPIView):
    serializer_class = ProductSerializer
    permission_classes = (IsAdmin,)
    pagination_class = PublicProductPagination

    def get_queryset(self):
        return (
            Product.objects.pending_review()
            .select_related("business", "category")
            .prefetch_related("images")
            .order_by("created_at")
        )


class AdminProductReviewBaseView(generics.GenericAPIView):
    serializer_class = ProductSerializer
    permission_classes = (IsAdmin,)

    def get_queryset(self):
        return (
            Product.objects.filter(is_active=True)
            .select_related("business__vendor", "category")
            .prefetch_related("images")
        )


@extend_schema(
    tags=["products"],
    summary="Approve a product (administrators)",
    request=None,
    description="Makes the product public and notifies the vendor.",
)
class AdminProductApproveView(AdminProductReviewBaseView):
    @transaction.atomic
    def post(self, request, pk):
        product = self.get_object()

        if product.approved:
            raise serializers.ValidationError("This product is already approved.")

        product.approved = True
        product.rejection_reason = ""
        product.reviewed_by = request.user
        product.reviewed_at = timezone.now()
        product.save(
            update_fields=[
                "approved",
                "rejection_reason",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
            ]
        )

        record_audit(
            actor=request.user,
            action="product.approved",
            target=product,
            details={"business": str(product.business_id)},
        )

        # Notify only if the database change actually committed.
        transaction.on_commit(lambda: notify_listing_approved(product))

        return Response(self.get_serializer(product).data)


@extend_schema(
    tags=["products"],
    summary="Reject a product (administrators)",
    request=ProductRejectSerializer,
    description=(
        "Hides the product, stores the reason and notifies the vendor. "
        "The vendor can edit the product to send it for review again."
    ),
)
class AdminProductRejectView(AdminProductReviewBaseView):
    @transaction.atomic
    def post(self, request, pk):
        product = self.get_object()

        if not product.approved and product.rejection_reason:
            raise serializers.ValidationError("This product is already rejected.")

        data = ProductRejectSerializer(data=request.data)
        data.is_valid(raise_exception=True)

        product.approved = False
        product.rejection_reason = data.validated_data["reason"]
        product.reviewed_by = request.user
        product.reviewed_at = timezone.now()
        product.save(
            update_fields=[
                "approved",
                "rejection_reason",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
            ]
        )

        # The reason itself stays on the product; the log only notes the action.
        record_audit(
            actor=request.user,
            action="product.rejected",
            target=product,
            details={"business": str(product.business_id)},
        )

        transaction.on_commit(lambda: notify_listing_rejected(product))

        return Response(self.get_serializer(product).data)


BULK_COLUMNS = (
    "business_id",
    "category_id",
    "name",
    "description",
    "price",
    "stock_quantity",
)
BULK_REQUIRED_COLUMNS = ("category_id", "name", "price")


@extend_schema(
    tags=["products"],
    summary="Bulk upload merchandise (vendors)",
    description=(
        "Upload a CSV file to create many products at once. Every row is "
        "validated with the same rules as a single product. Valid rows are "
        "created as unapproved products and stay hidden from customers "
        "until an administrator approves them; "
        "invalid rows are returned with the row number and the errors. "
        "business_id can be left blank if the vendor owns exactly one "
        "approved Pet Merchandise business."
    ),
    request={
        "multipart/form-data": {
            "type": "object",
            "properties": {"file": {"type": "string", "format": "binary"}},
            "required": ["file"],
        }
    },
    responses={
        200: inline_serializer(
            name="ProductBulkUploadResult",
            fields={
                "created": serializers.IntegerField(),
                "created_ids": serializers.ListField(
                    child=serializers.IntegerField()
                ),
                "failed": serializers.ListField(child=serializers.DictField()),
            },
        ),
        400: OpenApiResponse(
            description="Whole-file problem (see the 'file' error message)."
        ),
    },
)
class ProductBulkUploadView(APIView):
    permission_classes = (IsVendor,)
    parser_classes = (MultiPartParser, FormParser)

    @transaction.atomic
    def post(self, request):
        rows = read_bulk_csv(
            request.FILES.get("file"),
            BULK_COLUMNS,
            BULK_REQUIRED_COLUMNS,
        )

        # A vendor with exactly one approved, active Pet Merchandise business
        # doesn't need to fill business_id.
        eligible = list(
            Business.objects.filter(
                vendor=request.user,
                is_active=True,
                verification_status=Business.VerificationStatus.APPROVED,
                business_type=Business.BusinessType.PRODUCT_SELLER,
            )
        )
        default_business = eligible[0] if len(eligible) == 1 else None

        valid_serializers = []
        failed = []

        for row_number, data in rows:
            if "business_id" in data:
                data["business"] = data.pop("business_id")
            elif default_business:
                data["business"] = default_business.pk

            if "category_id" in data:
                data["category"] = data.pop("category_id")

            serializer = VendorProductSerializer(
                data=data, context={"request": request}
            )

            if serializer.is_valid():
                valid_serializers.append(serializer)
            else:
                failed.append({"row": row_number, "errors": serializer.errors})

        created_ids = []
        for serializer in valid_serializers:
            serializer.save()
            created_ids.append(serializer.instance.pk)

        return Response(
            {
                "created": len(valid_serializers),
                "created_ids": created_ids,
                "failed": failed,
            }
        )


@extend_schema(
    tags=["products"],
    summary="Download the merchandise bulk upload CSV template",
    description=(
        "Public CSV template with the required columns and two example "
        "rows. category_id values must come from GET /api/categories/, "
        "using an active merchandise category."
    ),
    responses={(200, "text/csv"): OpenApiTypes.STR},
)
class ProductBulkTemplateView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    def get(self, request):
        return csv_template_response(
            BULK_COLUMNS,
            [
                ",1,Dog Leash,Durable nylon leash 1.5m,25000,40",
                ",1,Cat Scratching Post,Sisal rope post 60cm,85000,15",
            ],
            "product_bulk_upload_template.csv",
        )
        

def read_performance_params(request):
    """Validate and return the performance query string."""
    serializer = PerformanceQuerySerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


PRODUCT_PERFORMANCE_SORTS = {
    "newest": ("-created_at", "-pk"),
    "top_selling": ("-units_sold", "-revenue", "name"),
    "revenue": ("-revenue", "-units_sold", "name"),
    "lowest_stock": ("stock_quantity", "name"),
    "name": ("name",),
}


@extend_schema(
    tags=["products"],
    summary="Sales and stock by vendor (administrators)",
    description=(
        "One row per merchandise business with units sold, revenue, number of "
        "paid orders, product count and low-stock count. Only paid, "
        "non-cancelled orders count as sales. Optional: date_from, date_to "
        "(YYYY-MM-DD), low_stock_threshold (default 5)."
    ),
    parameters=[PerformanceQuerySerializer],
)
class AdminVendorPerformanceView(generics.ListAPIView):
    serializer_class = BusinessPerformanceSerializer
    permission_classes = (IsAdmin,)
    pagination_class = PublicProductPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Business.objects.none()

        params = read_performance_params(self.request)
        return with_business_performance(
            date_from=params.get("date_from"),
            date_to=params.get("date_to"),
            low_stock_threshold=params["low_stock_threshold"],
        ).order_by("-units_sold", "-revenue", "name")


@extend_schema(
    tags=["products"],
    summary="Product sales and stock (administrators)",
    description=(
        "One row per product with units sold, revenue, current stock and a "
        "low-stock flag. Use business=<id> for one vendor's listings. "
        "Newest products come first by default; sort=top_selling gives the "
        "popular products; low_stock=true gives "
        "only the active products at or below the threshold. Filters: "
        "business, search, low_stock, low_stock_threshold, date_from, date_to."
    ),
    parameters=[PerformanceQuerySerializer],
)
class AdminProductPerformanceListView(generics.ListAPIView):
    serializer_class = ProductPerformanceSerializer
    permission_classes = (IsAdmin,)
    pagination_class = PublicProductPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Product.objects.none()

        params = read_performance_params(self.request)
        queryset = with_product_performance(
            Product.objects.select_related("business", "category"),
            date_from=params.get("date_from"),
            date_to=params.get("date_to"),
            low_stock_threshold=params["low_stock_threshold"],
        )

        if "business" in params:
            queryset = queryset.filter(business_id=params["business"])

        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(name__icontains=search)

        if params.get("low_stock"):
            queryset = queryset.filter(is_low_stock=True)

        return queryset.order_by(*PRODUCT_PERFORMANCE_SORTS[params["sort"]])
