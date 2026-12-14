from django.urls import path

from .bulk_views import ServiceBulkTemplateView, ServiceBulkUploadView
from .views import (
    AdminPendingServiceListView,
    AdminServiceApproveView,
    AdminServiceCreateView,
    AdminServiceListView,
    AdminServiceRejectView,
    PublicServiceDetailView,
    PublicServiceListView,
    ServiceAvailabilityCalendarView,
    ServiceCreateView,
    ServiceDetailView,
    ServiceSlotDeleteView,
    ServiceSlotListCreateView,
)
from .weekly_hours_views import ServiceWeeklyHoursView

urlpatterns = [
    path("", ServiceCreateView.as_view(), name="service-create"),
    path(
        "bulk-upload/",
        ServiceBulkUploadView.as_view(),
        name="service-bulk-upload",
    ),
    path(
        "bulk-upload/template/",
        ServiceBulkTemplateView.as_view(),
        name="service-bulk-template",
    ),
    path("public/", PublicServiceListView.as_view(), name="service-public-list"),
    path("admin/", AdminServiceListView.as_view(), name="service-admin-list"),
    path(
        "admin/pending/",
        AdminPendingServiceListView.as_view(),
        name="service-admin-pending",
    ),

    path(
    "public/<int:pk>/",
    PublicServiceDetailView.as_view(),
    name="service-public-detail",
    ),
    path(
        "admin/create/",
        AdminServiceCreateView.as_view(),
        name="service-admin-create",
    ),
    path(
        "admin/<int:pk>/approve/",
        AdminServiceApproveView.as_view(),
        name="service-admin-approve",
    ),
    path(
        "admin/<int:pk>/reject/",
        AdminServiceRejectView.as_view(),
        name="service-admin-reject",
    ),
    path("<int:pk>/", ServiceDetailView.as_view(), name="service-detail"),
    path("<int:service_id>/slots/",  ServiceSlotListCreateView.as_view(), name="service-slot-list",),
    path("<int:service_id>/slots/<int:pk>/", ServiceSlotDeleteView.as_view(), name="service-slot-detail",),
    path("<int:service_id>/availability/", ServiceAvailabilityCalendarView.as_view(), name="service-availability",),
    path(
        "<int:service_id>/weekly-hours/",
        ServiceWeeklyHoursView.as_view(),
        name="service-weekly-hours",
    ),
]
