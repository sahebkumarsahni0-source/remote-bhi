from rest_framework import permissions
from apps.accounts.models import User


class IsAdminOrSupportStaff(permissions.BasePermission):
    """Restricts admin dashboard endpoints strictly to authorized staff/support agents."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or user.is_blocked or user.is_deleted:
            return False
        return user.role in (
            User.Role.SUPPORT_AGENT,
            User.Role.ADMIN,
            User.Role.SUPER_ADMIN,
        ) or user.is_staff
