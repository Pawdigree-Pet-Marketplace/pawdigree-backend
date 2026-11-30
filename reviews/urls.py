from django.urls import path

from .views import (
    AdminReviewVisibilityView,
    MyReviewListView,
    ReviewCreateView,
    ReviewDetailView,
    ReviewEligibilityView,
    ReviewListView,
    ReviewReplyListCreateView,
    ReviewReplyDeleteView,
    VendorReviewListView,
)

urlpatterns = [
    path("", ReviewCreateView.as_view(), name="review-create"),
    # Alias retained for clients already using the reviews route family.
    path("vendor/", VendorReviewListView.as_view(), name="vendor-review-list"),
    path("mine/", MyReviewListView.as_view(), name="review-mine"),
    path("can-review/", ReviewEligibilityView.as_view(), name="review-can-review"),
    path("<int:pk>/", ReviewDetailView.as_view(), name="review-detail"),
    path("<int:pk>/visibility/", AdminReviewVisibilityView.as_view(), name="review-visibility"),
    path("<int:pk>/replies/", ReviewReplyListCreateView.as_view(), name="review-replies"),
    path("replies/<int:pk>/", ReviewReplyDeleteView.as_view(), name="review-reply-detail"),
    path("<str:kind>/<int:pk>/", ReviewListView.as_view(), name="review-list"),
    
]
