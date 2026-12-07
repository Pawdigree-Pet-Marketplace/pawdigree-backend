from django.urls import path

from .views import VendorReviewListView

urlpatterns = [
    # Canonical frontend endpoint: /api/vendor/reviews/.
    path("", VendorReviewListView.as_view(), name="vendor-review-list-exact"),
]
