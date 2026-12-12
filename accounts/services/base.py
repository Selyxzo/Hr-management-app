
from abc import ABC, abstractmethod

from accounts.models import User


class BaseUserService(ABC):
    """
    Abstract contract for user-related business operations.
    """

    @abstractmethod
    def get_queryset(self):
        """Return the base user queryset."""
        raise NotImplementedError

    def get_by_id(self, user_id: int) -> User:
        return self.get_queryset().get(pk=user_id)

    def get_by_email(self, email: str) -> User:
        return self.get_queryset().get(email=email)

    def get_all(self):
        return self.get_queryset().order_by("-date_joined")
