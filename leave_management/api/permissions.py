from rest_framework.permissions import BasePermission

from accounts.models import User


class IsManagerOrHRManager(BasePermission):
    message = "Only managers and HR managers can review leave requests."

    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role
            in {User.Role.MANAGER, User.Role.HR_MANAGER}
        )
