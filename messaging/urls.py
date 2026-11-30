from django.urls import path

from .views import (
    ConversationCreateView,
    ConversationMessageListCreateView,
    ConversationReadView,
    CustomerConversationListView,
    VendorConversationListView,
)

urlpatterns = [
    path("", ConversationCreateView.as_view(), name="conversation-list-create"),
    path(
        "<uuid:conversation_id>/messages/",
        ConversationMessageListCreateView.as_view(),
        name="conversation-messages",
    ),
    path(
        "<uuid:conversation_id>/read/",
        ConversationReadView.as_view(),
        name="conversation-read",
    ),
]

vendor_urlpatterns = [
    path("", VendorConversationListView.as_view(), name="vendor-conversation-list"),
]
