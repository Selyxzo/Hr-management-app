
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import User
from .base import BaseUserService


class UserService(BaseUserService):

    ALLOWED_UPDATE_FIELDS = {
        "email",
        "first_name",
        "last_name",
        "role",
    }

    def get_queryset(self):
        return User.objects.all()

    @transaction.atomic
    def create(
        self,
        *,
        email: str,
        password: str,
        role: str = User.Role.EMPLOYEE,
        first_name: str = "",
        last_name: str = "",
    ) -> User:

        if role not in User.Role.values:
            raise ValidationError("Invalid user role.")

        if self.get_queryset().filter(email=email).exists():
            raise ValidationError({
                "email": "User with this email already exists."
            })

        return User.objects.create_user(
            email=email,
            password=password,
            role=role,
            first_name=first_name,
            last_name=last_name,
        )

    @transaction.atomic
    def update(self, user: User, **data) -> User:

        invalid_fields = set(data) - self.ALLOWED_UPDATE_FIELDS

        if invalid_fields:
            raise ValidationError({
                "fields": f"Unsupported fields: {invalid_fields}"
            })

        if "role" in data and data["role"] not in User.Role.values:
            raise ValidationError({
                "role": "Invalid user role."
            })

        if not user.is_active:
            raise ValidationError("Cannot update an inactive user.")

        if "email" in data:
            email = User.objects.normalize_email(data["email"].strip())
            if User.objects.filter(email__iexact=email).exclude(
                pk=user.pk
            ).exists():
                raise ValidationError({
                    "email": "A user with this email already exists."
                })
            data["email"] = email

        for field, value in data.items():
            setattr(user, field, value)

        if data:
            user.save(update_fields=list(data.keys()))

        return user

    @transaction.atomic
    def deactivate(self, user: User, *, actor: User) -> User:

        user = self.get_queryset().select_for_update().get(pk=user.pk)

        if user.pk == actor.pk:
            raise ValidationError("Cannot deactivate your own account.")

        if not user.is_active:
            raise ValidationError("User is already inactive.")

        user.is_active = False
        user.save(update_fields=["is_active"])

        return user

    @transaction.atomic
    def activate(self, user: User) -> User:

        user = self.get_queryset().select_for_update().get(pk=user.pk)

        if user.is_active:
            raise ValidationError("User is already active.")

        user.is_active = True
        user.save(update_fields=["is_active"])

        return user

    @transaction.atomic
    def change_role(self, user: User, role: str) -> User:

        if role not in User.Role.values:
            raise ValidationError("Invalid user role.")

        if not user.is_active:
            raise ValidationError("Cannot change role of inactive user.")

        user.role = role
        user.save(update_fields=["role"])

        return user
