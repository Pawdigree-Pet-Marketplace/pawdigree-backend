from django.urls import path

from .payout_views import PayoutMethodDetailView, PayoutMethodListCreateView
from .views import VendorWalletTransactionListView, VendorWalletView
from .withdrawal_views import WithdrawalDetailView, WithdrawalListCreateView

urlpatterns = [
    path("", VendorWalletView.as_view(), name="vendor-wallet"),
    path(
        "transactions/",
        VendorWalletTransactionListView.as_view(),
        name="vendor-wallet-transactions",
    ),
    path(
        "payout-methods/",
        PayoutMethodListCreateView.as_view(),
        name="vendor-payout-methods",
    ),
    path(
        "payout-methods/<int:pk>/",
        PayoutMethodDetailView.as_view(),
        name="vendor-payout-method-detail",
    ),
    path(
        "withdrawals/",
        WithdrawalListCreateView.as_view(),
        name="vendor-withdrawals",
    ),
    path(
        "withdrawals/<int:pk>/",
        WithdrawalDetailView.as_view(),
        name="vendor-withdrawal-detail",
    ),
]
