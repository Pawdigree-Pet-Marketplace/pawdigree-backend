from django.urls import path

from .views import VendorConversationListView

urlpatterns = [
    path("", VendorConversationListView.as_view(), name="vendor-conversation-list"),
]
