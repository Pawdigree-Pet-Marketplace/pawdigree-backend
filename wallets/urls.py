from django.urls import path

from .views import VendorWalletTransactionListView, VendorWalletView

urlpatterns = [
    path("", VendorWalletView.as_view(), name="vendor-wallet"),
    path(
        "transactions/",
        VendorWalletTransactionListView.as_view(),
        name="vendor-wallet-transactions",
    ),
]
