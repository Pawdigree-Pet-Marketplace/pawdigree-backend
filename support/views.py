from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import User

from .models import CUSTOMER_CATEGORIES, VENDOR_CATEGORIES, SupportRequest
from .permissions import IsSupportAdmin, IsSupportRequester
from .serializers import (
    AdminSupportRequestSerializer,
    SupportAssignmentSerializer,
    SupportMessageCreateSerializer,
    SupportMessageSerializer,
    SupportRequestCreateSerializer,
    SupportRequestSummarySerializer,
    SupportStatusUpdateSerializer,
)
from .services import (
    add_support_message,
    assign_support_request,
    change_support_request_status,
    create_support_request,
)


class SupportRequestPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 50


class SupportRequesterViewMixin:
    permission_classes = (IsAuthenticated, IsSupportRequester)

    def get_requester_categories(self):
        if self.request.user.role == User.Role.CUSTOMER:
            return CUSTOMER_CATEGORIES
        return VENDOR_CATEGORIES

@extend_schema(
    tags=["support"],
    summary="List or create my support requests",
    parameters=[
        OpenApiParameter("status", str, description="Filter by request status."),
        OpenApiParameter("category", str, description="Filter by requester category."),
        OpenApiParameter("search", str, description="Search ticket reference or subject."),
        OpenApiParameter("page", int),
        OpenApiParameter("page_size", int, description="Default 20, maximum 50."),
    ],
)
class SupportRequestListCreateView(
    SupportRequesterViewMixin,
    generics.ListCreateAPIView,
):
    pagination_class = SupportRequestPagination

    def get_serializer_class(self):
        if self.request.method == "POST":
            return SupportRequestCreateSerializer
        return SupportRequestSummarySerializer

    def get_queryset(self):
        queryset = SupportRequest.objects.filter(
            requester=self.request.user
        )
        params = self.request.query_params

        status_value = params.get("status", "").strip().upper()
        if status_value:
            if status_value not in SupportRequest.Status.values:
                raise ValidationError({"status": "Not a valid support request status."})
            queryset = queryset.filter(status=status_value)

        category = params.get("category", "").strip().upper()
        if category:
            if category not in self.get_requester_categories():
                raise ValidationError({
                    "category": "Not a valid category for this requester type."
                })
            queryset = queryset.filter(category=category)

        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(ticket_reference__icontains=search)
                | Q(subject__icontains=search)
            )

        return queryset.order_by("-updated_at", "-created_at")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        support_request = create_support_request(
            requester=request.user,
            **serializer.validated_data,
        )
        return Response(
            SupportRequestSummarySerializer(support_request).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema(tags=["support"], summary="Retrieve my support request")
class SupportRequestDetailView(
    SupportRequesterViewMixin,
    generics.RetrieveAPIView,
):
    serializer_class = SupportRequestSummarySerializer
    lookup_field = "request_id"
    lookup_url_kwarg = "request_id"

    def get_queryset(self):
        return SupportRequest.objects.filter(requester=self.request.user)


@extend_schema(tags=["support"], summary="List or reply to my support request messages")
class SupportMessageListCreateView(
    SupportRequesterViewMixin,
    generics.ListCreateAPIView,
):
    serializer_class = SupportMessageSerializer
    pagination_class = SupportRequestPagination

    def get_parent_request(self):
        return get_object_or_404(
            SupportRequest.objects.filter(requester=self.request.user),
            request_id=self.kwargs["request_id"],
        )

    def get_queryset(self):
        support_request = self.get_parent_request()
        return support_request.messages.select_related("sender").order_by(
            "created_at", "message_id"
        )

    def get_serializer_class(self):
        if self.request.method == "POST":
            return SupportMessageCreateSerializer
        return SupportMessageSerializer

    def create(self, request, *args, **kwargs):
        support_request = self.get_parent_request()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = add_support_message(
            request_id=support_request.pk,
            sender=request.user,
            body=serializer.validated_data["body"],
        )
        return Response(
            SupportMessageSerializer(message).data,
            status=status.HTTP_201_CREATED,
        )


class SupportAdminRequestListView(generics.ListAPIView):
    serializer_class = AdminSupportRequestSerializer
    permission_classes = (IsAuthenticated, IsSupportAdmin)
    pagination_class = SupportRequestPagination

    def get_queryset(self):
        queryset = SupportRequest.objects.select_related(
            "requester", "assigned_to"
        )
        params = self.request.query_params

        requester_type = params.get("requester_type", "").strip().upper()
        if requester_type:
            if requester_type not in SupportRequest.RequesterType.values:
                raise ValidationError({"requester_type": "Not a valid requester type."})
            queryset = queryset.filter(requester_type=requester_type)

        status_value = params.get("status", "").strip().upper()
        if status_value:
            if status_value not in SupportRequest.Status.values:
                raise ValidationError({"status": "Not a valid support request status."})
            queryset = queryset.filter(status=status_value)

        category = params.get("category", "").strip().upper()
        if category:
            if category not in SupportRequest.Category.values:
                raise ValidationError({"category": "Not a valid support request category."})
            if requester_type == SupportRequest.RequesterType.CUSTOMER and category not in CUSTOMER_CATEGORIES:
                raise ValidationError({
                    "category": "Category is not valid for CUSTOMER requests."
                })
            if requester_type == SupportRequest.RequesterType.VENDOR and category not in VENDOR_CATEGORIES:
                raise ValidationError({
                    "category": "Category is not valid for VENDOR requests."
                })
            queryset = queryset.filter(category=category)

        assigned_to = params.get("assigned_to", "").strip()
        if assigned_to:
            if assigned_to.lower() in ("unassigned", "null"):
                queryset = queryset.filter(assigned_to__isnull=True)
            else:
                try:
                    assigned_to_id = int(assigned_to)
                except ValueError:
                    raise ValidationError({
                        "assigned_to": "Use an administrator ID or 'unassigned'."
                    })
                queryset = queryset.filter(assigned_to_id=assigned_to_id)

        search = params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(ticket_reference__icontains=search)
                | Q(subject__icontains=search)
                | Q(requester__username__icontains=search)
                | Q(requester__first_name__icontains=search)
                | Q(requester__last_name__icontains=search)
                | Q(requester__email__icontains=search)
            )

        return queryset.order_by("-updated_at", "-created_at")


class SupportAdminRequestDetailView(generics.RetrieveAPIView):
    serializer_class = AdminSupportRequestSerializer
    permission_classes = (IsAuthenticated, IsSupportAdmin)
    lookup_field = "request_id"
    lookup_url_kwarg = "request_id"

    def get_queryset(self):
        return SupportRequest.objects.select_related("requester", "assigned_to")


class SupportAdminAssignmentView(generics.GenericAPIView):
    serializer_class = SupportAssignmentSerializer
    permission_classes = (IsAuthenticated, IsSupportAdmin)

    def patch(self, request, request_id):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        support_request = assign_support_request(
            request_id=request_id,
            actor=request.user,
            assigned_to=serializer.validated_data["assigned_to"],
        )
        return Response(AdminSupportRequestSerializer(support_request).data)


class SupportAdminStatusView(generics.GenericAPIView):
    serializer_class = SupportStatusUpdateSerializer
    permission_classes = (IsAuthenticated, IsSupportAdmin)

    def patch(self, request, request_id):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        support_request = change_support_request_status(
            request_id=request_id,
            actor=request.user,
            new_status=serializer.validated_data["status"],
        )
        return Response(AdminSupportRequestSerializer(support_request).data)


class SupportAdminMessageListCreateView(generics.ListCreateAPIView):
    permission_classes = (IsAuthenticated, IsSupportAdmin)
    pagination_class = SupportRequestPagination

    def get_request_object(self):
        return get_object_or_404(
            SupportRequest.objects,
            request_id=self.kwargs["request_id"],
        )

    def get_queryset(self):
        support_request = self.get_request_object()
        return support_request.messages.select_related("sender").order_by(
            "created_at", "message_id"
        )

    def get_serializer_class(self):
        if self.request.method == "POST":
            return SupportMessageCreateSerializer
        return SupportMessageSerializer

    def create(self, request, *args, **kwargs):
        support_request = self.get_request_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = add_support_message(
            request_id=support_request.pk,
            sender=request.user,
            body=serializer.validated_data["body"],
        )
        return Response(
            SupportMessageSerializer(message).data,
            status=status.HTTP_201_CREATED,
        )