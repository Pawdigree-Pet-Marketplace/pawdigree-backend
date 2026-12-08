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
from .permissions import IsSupportRequester
from .serializers import (
    SupportMessageCreateSerializer,
    SupportMessageSerializer,
    SupportRequestCreateSerializer,
    SupportRequestSummarySerializer,
)
from .services import add_support_message, create_support_request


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