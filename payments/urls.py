from django.conf import settings
from django.urls import path

from .refund_views import AdminMarkRefundedView, AdminRefundPaymentListView
from .views import (
    AdminPaymentListView,
    MyPaymentListView,
    PaymentMethodListView,
    PaymentStatusView,
    PaymentWebhookView,
    SandboxPaymentSimulationView,
    SavedPaymentPreferenceListCreateView,
    SavedPaymentPreferenceRetrieveUpdateDestroyView,
    StartPaymentView,
    VendorPaymentListView,
)

urlpatterns = [
    path("methods/", PaymentMethodListView.as_view(), name="payment-methods"),
    path("start/", StartPaymentView.as_view(), name="payment-start"),
    path("orders/<int:order_id>/", PaymentStatusView.as_view(), name="payment-status"),
    path("webhook/", PaymentWebhookView.as_view(), name="payment-webhook"),
    path(
        "admin/refunds/",
        AdminRefundPaymentListView.as_view(),
        name="payment-admin-refunds",
    ),
    path(
        "admin/refunds/<int:pk>/mark-refunded/",
        AdminMarkRefundedView.as_view(),
        name="payment-admin-mark-refunded",
    ),
    path("mine/", MyPaymentListView.as_view(), name="payment-mine"),
    path("saved/", SavedPaymentPreferenceListCreateView.as_view(), name="payment-saved-list"),
    path(
        "saved/<int:pk>/",
        SavedPaymentPreferenceRetrieveUpdateDestroyView.as_view(),
        name="payment-saved-detail",
    ),
    path("vendor/", VendorPaymentListView.as_view(), name="payment-vendor-list"),
    path("admin/", AdminPaymentListView.as_view(), name="payment-admin-list"),
]

# Never register the simulation endpoint in production.
if (
    settings.DEBUG
    and settings.PAYMENT_GATEWAY_CLASS
    == "payments.gateways.sandbox.SandboxGateway"
):
    urlpatterns.append(
        path(
            "sandbox/simulate/",
            SandboxPaymentSimulationView.as_view(),
            name="sandbox-payment-simulate",
        )
    )
