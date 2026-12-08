from rest_framework.permissions import BasePermission

from accounts.models import User


class IsSupportRequester(BasePermission):
    """Allow active Customers and Vendors to use requester Support APIs."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.status == User.AccountStatus.ACTIVE
            and user.role in (User.Role.CUSTOMER, User.Role.VENDOR)
        )


class IsSupportAdmin(BasePermission):
    """Allow only active ADMIN and SYSTEM_ADMIN role accounts."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.status == User.AccountStatus.ACTIVE
            and user.role in (User.Role.ADMIN, User.Role.SYSTEM_ADMIN)
        )