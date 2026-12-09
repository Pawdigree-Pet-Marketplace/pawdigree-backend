from django.urls import path

from .views import (
    SupportAdminAssignmentView,
    SupportAdminMessageListCreateView,
    SupportAdminRequestDetailView,
    SupportAdminRequestListView,
    SupportAdminStatusView,
)

urlpatterns = [
    path("requests/", SupportAdminRequestListView.as_view(), name="support-admin-request-list"),
    path(
        "requests/<uuid:request_id>/",
        SupportAdminRequestDetailView.as_view(),
        name="support-admin-request-detail",
    ),
    path(
        "requests/<uuid:request_id>/assignment/",
        SupportAdminAssignmentView.as_view(),
        name="support-admin-request-assignment",
    ),
    path(
        "requests/<uuid:request_id>/status/",
        SupportAdminStatusView.as_view(),
        name="support-admin-request-status",
    ),
    path(
        "requests/<uuid:request_id>/messages/",
        SupportAdminMessageListCreateView.as_view(),
        name="support-admin-request-messages",
    ),
]