from rest_framework.permissions import BasePermission

from accounts.models import User


class IsHRManager(BasePermission):
    message = "Only HR managers can perform this action."

    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role == User.Role.HR_MANAGER
        )