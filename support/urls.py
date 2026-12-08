from django.urls import path

from .views import SupportRequestDetailView, SupportRequestListCreateView

urlpatterns = [
    path("requests/", SupportRequestListCreateView.as_view(), name="support-request-list"),
    path(
        "requests/<uuid:request_id>/",
        SupportRequestDetailView.as_view(),
        name="support-request-detail",
    ),
]