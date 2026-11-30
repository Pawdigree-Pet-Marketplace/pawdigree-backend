from django.urls import path

from .views import VendorDashboardStatsView

urlpatterns = [
    path("stats/", VendorDashboardStatsView.as_view(), name="vendor-dashboard-stats"),
]
