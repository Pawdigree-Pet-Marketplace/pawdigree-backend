
from django.urls import path

from .refund_views import (
    CustomerRefundRequestDetailView,
    CustomerRefundRequestListCreateView,
)
from .views import (
    AdminVendorOrderListView,
    AdminVendorOrderRefundView,
    AdminVendorOrderStatusView,
    CheckoutView,
    CustomerOrderDetailView,
    CustomerOrderListView,
    VendorOrderListView,
    VendorOrderStatusView,
)

urlpatterns = [
    path("checkout/", CheckoutView.as_view(), name="order-checkout"),
    path(
        "refund-requests/",
        CustomerRefundRequestListCreateView.as_view(),
        name="customer-refund-request-list",
    ),
    path(
        "refund-requests/<int:pk>/",
        CustomerRefundRequestDetailView.as_view(),
        name="customer-refund-request-detail",
    ),
    path("my-orders/", CustomerOrderListView.as_view(), name="customer-order-list"),
    path(
        "my-orders/<int:pk>/",
        CustomerOrderDetailView.as_view(),
        name="customer-order-detail",
    ),
    path("vendor/", VendorOrderListView.as_view(), name="vendor-order-list"),
    path(
        "vendor/<int:pk>/status/",
        VendorOrderStatusView.as_view(),
        name="vendor-order-status",
    ),
    path("admin/vendor-orders/", AdminVendorOrderListView.as_view(), name="admin-vendor-order-list"),
    path("admin/vendor-orders/<int:pk>/status/", AdminVendorOrderStatusView.as_view(), name="admin-vendor-order-status"),
    path(
        "admin/vendor-orders/<int:pk>/refund/",
        AdminVendorOrderRefundView.as_view(),
        name="admin-vendor-order-refund",
    ),
]
