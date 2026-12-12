
from django.urls import path

from .refund_admin_views import (
    AdminRefundRequestApproveView,
    AdminRefundRequestDetailView,
    AdminRefundRequestListView,
    AdminRefundRequestProcessView,
    AdminRefundRequestRejectView,
)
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
    path(
        "admin/refund-requests/",
        AdminRefundRequestListView.as_view(),
        name="admin-refund-request-list",
    ),
    path(
        "admin/refund-requests/<int:pk>/",
        AdminRefundRequestDetailView.as_view(),
        name="admin-refund-request-detail",
    ),
    path(
        "admin/refund-requests/<int:pk>/approve/",
        AdminRefundRequestApproveView.as_view(),
        name="admin-refund-request-approve",
    ),
    path(
        "admin/refund-requests/<int:pk>/reject/",
        AdminRefundRequestRejectView.as_view(),
        name="admin-refund-request-reject",
    ),
    path(
        "admin/refund-requests/<int:pk>/process/",
        AdminRefundRequestProcessView.as_view(),
        name="admin-refund-request-process",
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
