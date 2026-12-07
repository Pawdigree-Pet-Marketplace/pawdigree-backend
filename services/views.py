
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
)
from rest_framework import generics, serializers, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from audit.services import record as record_audit
from businesses.models import Business
from categories.models import Category
from common.permissions import IsAdmin, IsVendor
from reviews.services import with_ratings

from .filters import filter_public_services
from .models import AvailabilitySlot, Service
from .notifications import (
    notify_listing_approved,
    notify_listing_rejected,
    notify_service_added_by_admin,
)
from .serializers import (
    AdminServiceCreateSerializer,
    AvailabilitySlotSerializer,
    PublicServiceSerializer,
    ServiceCalendarSerializer,
    ServiceCreateSerializer,
    ServiceRejectSerializer,
    ServiceSerializer,
    ServiceUpdateSerializer,
)


class PublicServicePagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 50


def public_services():
    """Services available to customers through active service categories.

    A service with no opening-hours windows stays hidden until the vendor
    adds one, because customers could not book it anyway.
    """

    return with_ratings(
        Service.objects.filter(
            Exists(AvailabilitySlot.objects.filter(service=OuterRef("pk"))),
            approved=True,
            is_active=True,
            business__is_active=True,
            business__verification_status=Business.VerificationStatus.APPROVED,
            business__business_type=Business.BusinessType.SERVICE_PROVIDER,
            category__is_active=True,
            category__kind=Category.Kind.SERVICES,
        )
        .select_related("business", "category"),
        "service",
    )


@extend_schema_view(
    get=extend_schema(
        tags=["services"],
        summary="List my services",
        description=(
            "Lists all active services belonging to businesses "
            "owned by the authenticated vendor."
        ),
        responses={200: ServiceSerializer(many=True)},
    ),
    post=extend_schema(
        tags=["services"],
        summary="Add a service",
        description=(
            "Creates a service for a business owned by the "
            "authenticated vendor."
        ),
        request=ServiceCreateSerializer,
        responses={201: ServiceSerializer},
    ),
)
class ServiceCreateView(generics.ListCreateAPIView):
    """List or create services for the authenticated vendor."""

    serializer_class = ServiceSerializer
    permission_classes = (IsAuthenticated, IsVendor)

    def get_queryset(self):
        return Service.objects.select_related("business").prefetch_related(
            "availability_slots",
        ).filter(
            business__vendor=self.request.user,
            is_active=True,
        )

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ServiceCreateSerializer
        return ServiceSerializer


@extend_schema(
    tags=["services"],
    summary="Browse available pet services",
    description=(
        "Public listing of active services offered by active, approved "
        "Service Provider businesses. A service's category must be an active "
        "category in the services catalogue. The image uses the service image "
        "when present, otherwise the business logo; it is null if neither "
        "exists. Availability is based on availability_status, not weekly "
        "availability slots."
    ),
    parameters=[
        OpenApiParameter(
            "search",
            str,
            description="Case-insensitive match in service name or description.",
        ),
        OpenApiParameter("category", int, description="Service category ID."),
        OpenApiParameter(
            "city_district",
            str,
            description="Case-insensitive business city or district match.",
        ),
        OpenApiParameter("min_price", float, description="Minimum service price."),
        OpenApiParameter("max_price", float, description="Maximum service price."),
        OpenApiParameter("page", int, description="Page number, starting at 1."),
        OpenApiParameter(
            "page_size",
            int,
            description="Results per page (default 12, maximum 50).",
        ),
    ],
    responses={200: PublicServiceSerializer(many=True)},
)
class PublicServiceListView(generics.ListAPIView):
    serializer_class = PublicServiceSerializer
    permission_classes = (AllowAny,)
    authentication_classes = ()
    pagination_class = PublicServicePagination

    def get_queryset(self):
        return filter_public_services(
            public_services(),
            self.request.query_params,
        )


# NEW: Public single-service details endpoint
@extend_schema(
    tags=["services"],
    summary="View public service details",
    description=(
        "Returns details of one active, approved service offered by an "
        "active, approved Service Provider business with an active "
        "service category. "
        "Unavailable or non-public services return 404."
    ),
    responses={200: PublicServiceSerializer},
)
class PublicServiceDetailView(generics.RetrieveAPIView):
    """Retrieve one service available to the public."""

    serializer_class = PublicServiceSerializer
    permission_classes = (AllowAny,)
    authentication_classes = ()

    def get_queryset(self):
        return public_services()


@extend_schema_view(
    get=extend_schema(
        tags=["services"],
        summary="View one of my services",
    ),
    put=extend_schema(tags=["services"], summary="Edit a service"),
    patch=extend_schema(tags=["services"], summary="Edit a service"),
    delete=extend_schema(
        tags=["services"],
        summary="Remove a service",
        description=(
            "Removes one of the authenticated vendor's services. The row is "
            "kept with is_active set to false, so it disappears from use "
            "without breaking anything that points at it."
        ),
    ),
)
class ServiceDetailView(generics.RetrieveUpdateDestroyAPIView):
    """View, edit or remove one of the authenticated vendor's services."""

    permission_classes = (IsAuthenticated, IsVendor)

    def get_queryset(self):
        # Only the vendor's own, non-removed services. Anyone else's service
        # (or a removed one) behaves as if it does not exist.
        return Service.objects.select_related("business").filter(
            business__vendor=self.request.user,
            is_active=True,
        )

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ServiceUpdateSerializer
        return ServiceSerializer

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


@extend_schema_view(
    get=extend_schema(tags=["services"], summary="List a service's time slots"),
    post=extend_schema(
        tags=["services"],
        summary="Add a time slot",
        description=(
            "Adds a weekly time slot (weekday 0 is Monday) to one of the "
            "authenticated vendor's services. The slot must be at least as "
            "long as the service and can't overlap another slot that day."
        ),
        request=AvailabilitySlotSerializer,
        responses={201: AvailabilitySlotSerializer},
    ),
)
class ServiceSlotListCreateView(generics.ListCreateAPIView):
    """List or add the weekly time slots of one of the vendor's services."""

    serializer_class = AvailabilitySlotSerializer
    permission_classes = (IsAuthenticated, IsVendor)

    def get_service(self, lock=False):
        # Only the vendor's own, non-removed services. Anyone else's service
        # behaves as if it does not exist (404).
        queryset = Service.objects.filter(
            business__vendor=self.request.user,
            is_active=True,
        )
        if lock:
            # Hold a lock on the service row until the request ends, so two
            # simultaneous requests can't both pass the overlap check.
            queryset = queryset.select_for_update(of=("self",))
        return get_object_or_404(queryset, pk=self.kwargs["service_id"])

    def get_queryset(self):
        # drf-spectacular builds the API docs without a real request.
        if getattr(self, "swagger_fake_view", False):
            return AvailabilitySlot.objects.none()
        return self.get_service().availability_slots.all()

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        service = self.get_service(lock=True)

        serializer = self.get_serializer(
            data=request.data,
            context={**self.get_serializer_context(), "service": service},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save(service=service)

        return Response(serializer.data, status=status.HTTP_201_CREATED)


@extend_schema(
    tags=["services"],
    summary="Remove a time slot",
    description=(
        "Deletes one weekly time slot of the authenticated vendor's own "
        "service. Another vendor's slot returns 404. The last remaining "
        "slot of a service cannot be deleted (400)."
    ),
)
class ServiceSlotDeleteView(generics.DestroyAPIView):
    """Remove one weekly time slot."""

    serializer_class = AvailabilitySlotSerializer
    permission_classes = (IsAuthenticated, IsVendor)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return AvailabilitySlot.objects.none()

        # The slot must belong to the service named in the URL, and that
        # service must be the vendor's own and still active. Otherwise it
        # behaves as if it does not exist.
        return AvailabilitySlot.objects.filter(
            service_id=self.kwargs["service_id"],
            service__business__vendor=self.request.user,
            service__is_active=True,
        )

    def destroy(self, request, *args, **kwargs):
        with transaction.atomic():
            slot = self.get_object()

            # Hold a lock on the service row until the request ends, so two
            # simultaneous deletes can't both see "another slot exists" and
            # leave the service with none.
            Service.objects.select_for_update(of=("self",)).get(
                pk=slot.service_id
            )

            has_other_slot = (
                AvailabilitySlot.objects.filter(service_id=slot.service_id)
                .exclude(pk=slot.pk)
                .exists()
            )
            if not has_other_slot:
                raise serializers.ValidationError(
                    {
                        "detail": (
                            "A service must keep at least one "
                            "opening-hours window."
                        )
                    }
                )

            slot.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(
    tags=["services"],
    summary="Weekly availability calendar for a service",
    description=(
        "Returns all seven days, Monday first, each with its time slots. "
        "Days with no slots return an empty list."
    ),
    responses=ServiceCalendarSerializer,
)
class ServiceAvailabilityCalendarView(generics.GenericAPIView):
    """The vendor's weekly calendar for one of their services."""

    serializer_class = ServiceCalendarSerializer
    permission_classes = (IsAuthenticated, IsVendor)

    def get(self, request, service_id):
        service = get_object_or_404(
            Service.objects.filter(business__vendor=request.user, is_active=True),
            pk=service_id,
        )

        # One query for all slots, then sorted into days in Python.
        # The model's default ordering already puts them in time order.
        slots = list(service.availability_slots.all())

        days = [
            {
                "weekday": weekday.value,
                "day": weekday.label,
                "slots": [slot for slot in slots if slot.weekday == weekday.value],
            }
            for weekday in AvailabilitySlot.Weekday
        ]

        payload = {
            "service_id": service.pk,
            "service_name": service.name,
            "duration": service.duration,
            "availability_status": service.availability_status,
            "days": days,
        }
        return Response(ServiceCalendarSerializer(payload).data)


@extend_schema(
    tags=["services"],
    summary="List services waiting for review (administrators)",
    description="Active services that are neither approved nor rejected, oldest first.",
)
class AdminPendingServiceListView(generics.ListAPIView):
    serializer_class = ServiceSerializer
    permission_classes = (IsAdmin,)
    pagination_class = PublicServicePagination

    def get_queryset(self):
        return (
            Service.objects.pending_review()
            .select_related("business", "category")
            .prefetch_related("availability_slots")
            .order_by("created_at")
        )


@extend_schema(
    tags=["services"],
    summary="List services by review status (administrators)",
    description=(
        "Active services, newest first. Use ?status=pending (waiting for a "
        "decision), approved, or rejected (the reason stays in "
        "rejection_reason). Without status, every active service is "
        "returned. Services a vendor has removed are not listed."
    ),
)
class AdminServiceListView(generics.ListAPIView):
    serializer_class = ServiceSerializer
    permission_classes = (IsAdmin,)
    pagination_class = PublicServicePagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Service.objects.none()

        queryset = Service.objects.filter(is_active=True)
        review_status = self.request.query_params.get("status")
        if review_status == "pending":
            queryset = queryset.pending_review()
        elif review_status == "approved":
            queryset = queryset.filter(approved=True)
        elif review_status == "rejected":
            queryset = queryset.filter(approved=False).exclude(rejection_reason="")
        elif review_status:
            raise serializers.ValidationError(
                {"status": "Not a valid review status."}
            )

        return (
            queryset.select_related("business", "category")
            .prefetch_related("availability_slots")
            .order_by("-created_at", "-service_id")
        )


@extend_schema(
    tags=["services"],
    summary="Create a service for a business (administrators)",
    description=(
        "An ADMIN or SYSTEM_ADMIN adds a service to any active, approved "
        "Pet Services business by sending its id in business. The service "
        "is approved immediately, so it skips review, and the vendor is "
        "notified. Availability windows, price, duration and category follow "
        "the same rules as when a vendor creates a service."
    ),
    responses={201: ServiceSerializer},
)
class AdminServiceCreateView(generics.CreateAPIView):
    serializer_class = AdminServiceCreateSerializer
    permission_classes = (IsAdmin,)

    @transaction.atomic
    def perform_create(self, serializer):
        service = serializer.save(
            approved=True,
            reviewed_by=self.request.user,
            reviewed_at=timezone.now(),
        )

        record_audit(
            actor=self.request.user,
            action="service.admin_created",
            target=service,
            details={"business": str(service.business_id)},
        )

        # Tell the vendor only if the service was actually saved.
        transaction.on_commit(lambda: notify_service_added_by_admin(service))


class AdminServiceReviewBaseView(generics.GenericAPIView):
    serializer_class = ServiceSerializer
    permission_classes = (IsAdmin,)

    def get_queryset(self):
        return Service.objects.filter(is_active=True).select_related(
            "business__vendor", "category"
        )


@extend_schema(
    tags=["services"],
    summary="Approve a service (administrators)",
    request=None,
    description=(
        "Marks the service as approved and notifies the vendor. Customers "
        "still only see it when its business and service category meet "
        "the public listing requirements."
    ),
)
class AdminServiceApproveView(AdminServiceReviewBaseView):
    @transaction.atomic
    def post(self, request, pk):
        service = self.get_object()

        if service.approved:
            raise serializers.ValidationError("This service is already approved.")

        service.approved = True
        service.rejection_reason = ""
        service.reviewed_by = request.user
        service.reviewed_at = timezone.now()
        service.save(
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
            action="service.approved",
            target=service,
            details={"business": str(service.business_id)},
        )

        # Notify only if the database change actually committed.
        transaction.on_commit(lambda: notify_listing_approved(service))

        return Response(self.get_serializer(service).data)


@extend_schema(
    tags=["services"],
    summary="Reject a service (administrators)",
    request=ServiceRejectSerializer,
    description=(
        "Hides the service, stores the reason and notifies the vendor. "
        "The vendor can edit the service to send it for review again."
    ),
)
class AdminServiceRejectView(AdminServiceReviewBaseView):
    @transaction.atomic
    def post(self, request, pk):
        service = self.get_object()

        if not service.approved and service.rejection_reason:
            raise serializers.ValidationError("This service is already rejected.")

        data = ServiceRejectSerializer(data=request.data)
        data.is_valid(raise_exception=True)

        service.approved = False
        service.rejection_reason = data.validated_data["reason"]
        service.reviewed_by = request.user
        service.reviewed_at = timezone.now()
        service.save(
            update_fields=[
                "approved",
                "rejection_reason",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
            ]
        )

        # The reason itself stays on the service; the log only notes the action.
        record_audit(
            actor=request.user,
            action="service.rejected",
            target=service,
            details={"business": str(service.business_id)},
        )

        transaction.on_commit(lambda: notify_listing_rejected(service))

        return Response(self.get_serializer(service).data)
