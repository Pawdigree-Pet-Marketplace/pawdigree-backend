from drf_spectacular.utils import inline_serializer
from rest_framework import serializers as rf_serializers
import uuid

from django.db.models import Count, OuterRef, Q, Subquery
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from businesses.models import Business
from common.permissions import IsCustomer, IsVendor

from .models import Conversation, Message
from .serializers import (
    ConversationCreateSerializer,
    ConversationSerializer,
    MessageCreateSerializer,
    MessageSerializer,
)
from .services import (
    create_or_get_conversation,
    create_reply,
    get_participant_conversation,
    mark_conversation_read,
)


class MessagePagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 50


BUSINESS_PARAM = OpenApiParameter(
    "business",
    str,
    description="Only conversations for this UUID business owned by the vendor.",
)


def with_conversation_list_fields(queryset, user):
    latest_message = (
        Message.objects.filter(conversation_id=OuterRef("pk"))
        .order_by("-created_at", "-message_id")
    )
    return queryset.annotate(
        _last_message_preview=Subquery(latest_message.values("body")[:1]),
        _unread_count=Count(
            "messages",
            filter=Q(messages__recipient=user, messages__is_read=False),
        ),
    )


@extend_schema(tags=["messaging"])
class ConversationCreateView(generics.ListCreateAPIView):
    serializer_class = ConversationCreateSerializer
    permission_classes = (IsCustomer,)
    pagination_class = MessagePagination

    def get_serializer_class(self):
        if self.request.method == "GET":
            return ConversationSerializer
        return ConversationCreateSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Conversation.objects.none()
        return with_conversation_list_fields(
            Conversation.objects.filter(customer=self.request.user)
            .select_related("customer", "vendor", "business")
            .order_by("-last_message_at", "-created_at"),
            self.request.user,
        )

    def create(self, request, *args, **kwargs):
        for key in ("sender", "recipient", "sender_id", "recipient_id"):
            if key in request.data:
                raise ValidationError({key: "Sender and recipient are derived automatically."})

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            business_id = uuid.UUID(str(serializer.validated_data["business"]))
        except (TypeError, ValueError, AttributeError):
            raise ValidationError({"business": "Not a valid business id."})
        try:
            business = Business.objects.select_related("vendor").get(pk=business_id)
        except Business.DoesNotExist:
            raise NotFound("Business not found.")

        conversation, message, created = create_or_get_conversation(
            request.user,
            business,
            serializer.validated_data.get("subject", ""),
            serializer.validated_data["message"],
        )
        conversation = with_conversation_list_fields(
            Conversation.objects.filter(pk=conversation.pk).select_related(
                "customer", "vendor", "business"
            ),
            request.user,
        ).get()
        return Response(
            {
                "conversation": ConversationSerializer(conversation, context={"request": request}).data,
                "message": MessageSerializer(message).data,
                "created": created,
            },
            status=status.HTTP_201_CREATED,
        )


@extend_schema(tags=["messaging"])
class CustomerConversationListView(generics.ListAPIView):
    serializer_class = ConversationSerializer
    permission_classes = (IsCustomer,)
    pagination_class = MessagePagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Conversation.objects.none()
        return with_conversation_list_fields(
            Conversation.objects.filter(customer=self.request.user)
            .select_related("customer", "vendor", "business")
            .order_by("-last_message_at", "-created_at"),
            self.request.user,
        )


@extend_schema(tags=["messaging"], parameters=[BUSINESS_PARAM])
class VendorConversationListView(generics.ListAPIView):
    serializer_class = ConversationSerializer
    permission_classes = (IsVendor,)
    pagination_class = MessagePagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Conversation.objects.none()
        queryset = with_conversation_list_fields(
            Conversation.objects.filter(business__vendor=self.request.user, vendor=self.request.user)
            .select_related("customer", "vendor", "business")
            .order_by("-last_message_at", "-created_at"),
            self.request.user,
        )
        raw = self.request.query_params.get("business")
        if raw:
            try:
                business_id = uuid.UUID(raw)
            except ValueError:
                raise ValidationError({"business": "Not a valid business id."})
            if not Business.objects.filter(pk=business_id, vendor=self.request.user).exists():
                raise NotFound("Business not found.")
            queryset = queryset.filter(business_id=business_id)
        return queryset


@extend_schema(tags=["messaging"])
class ConversationMessageListCreateView(generics.ListCreateAPIView):
    permission_classes = (IsCustomer | IsVendor,)
    pagination_class = MessagePagination

    def get_conversation(self):
        return get_participant_conversation(self.kwargs["conversation_id"], self.request.user)

    def get_queryset(self):
        conversation = self.get_conversation()
        return conversation.messages.select_related("sender", "recipient")

    def get_serializer_class(self):
        if self.request.method == "POST":
            return MessageCreateSerializer
        return MessageSerializer

    def create(self, request, *args, **kwargs):
        for key in ("sender", "recipient", "sender_id", "recipient_id"):
            if key in request.data:
                raise ValidationError({key: "Sender and recipient are derived automatically."})
        conversation = self.get_conversation()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = create_reply(
            conversation.pk,
            request.user,
            serializer.validated_data["body"],
        )
        return Response(MessageSerializer(message).data, status=status.HTTP_201_CREATED)


@extend_schema(
    tags=["messaging"],
    summary="Mark a conversation as read",
    request=None,
    responses=inline_serializer(
        name="ConversationReadResponse",
        fields={
            "conversation_id": rf_serializers.CharField(),
            "marked_read": rf_serializers.IntegerField(),
            "unread_count": rf_serializers.IntegerField(),
        },
    ),
)
class ConversationReadView(generics.GenericAPIView):
    permission_classes = (IsCustomer | IsVendor,)

    def post(self, request, conversation_id):
        marked_read, unread_count = mark_conversation_read(conversation_id, request.user)
        return Response({
            "conversation_id": str(conversation_id),
            "marked_read": marked_read,
            "unread_count": unread_count,
        })
