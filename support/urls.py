from django.urls import path

from .views import (
    SupportMessageListCreateView,
    SupportRequestDetailView,
    SupportRequestListCreateView,
)

urlpatterns = [
    path("requests/", SupportRequestListCreateView.as_view(), name="support-request-list"),
    path(
        "requests/<uuid:request_id>/",
        SupportRequestDetailView.as_view(),
        name="support-request-detail",
    ),
    path(
        "requests/<uuid:request_id>/messages/",
        SupportMessageListCreateView.as_view(),
        name="support-request-messages",
    ),
]