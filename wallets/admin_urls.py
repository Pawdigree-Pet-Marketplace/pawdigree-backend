from django.urls import path

from .admin_withdrawal_views import (
    AdminWithdrawalApproveView,
    AdminWithdrawalDetailView,
    AdminWithdrawalListView,
    AdminWithdrawalMarkPaidView,
    AdminWithdrawalRejectView,
    AdminWithdrawalSummaryView,
)

urlpatterns = [
    path(
        "withdrawals/",
        AdminWithdrawalListView.as_view(),
        name="admin-withdrawal-list",
    ),
    path(
        "withdrawals/<int:pk>/",
        AdminWithdrawalDetailView.as_view(),
        name="admin-withdrawal-detail",
    ),
    path(
        "withdrawals/<int:pk>/approve/",
        AdminWithdrawalApproveView.as_view(),
        name="admin-withdrawal-approve",
    ),
    path(
        "withdrawals/<int:pk>/reject/",
        AdminWithdrawalRejectView.as_view(),
        name="admin-withdrawal-reject",
    ),
    path(
        "withdrawals/<int:pk>/mark-paid/",
        AdminWithdrawalMarkPaidView.as_view(),
        name="admin-withdrawal-mark-paid",
    ),
    path(
        "withdrawals/summary/",
        AdminWithdrawalSummaryView.as_view(),
        name="admin-withdrawal-summary",
    ),
]
