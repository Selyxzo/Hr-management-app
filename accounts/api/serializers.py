from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from common.api import HypermediaModelSerializer

from accounts.models import User


class UserCreateSerializer(HypermediaModelSerializer):
    password = serializers.CharField(
        write_only=True,
        required=True,
        validators=[validate_password],
        style={"input_type": "password"}
    )

    class Meta:
        model = User
        fields = [
            "email",
            "password",
            "first_name",
            "last_name",
            "role",
        ]

    def validate_email(self, value):
        value = User.objects.normalize_email(value)

        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "A user with this email already exists."
            )

        return value

    def validate_role(self, value):
        if value not in User.Role.values:
            raise serializers.ValidationError("Invalid user role.")

        return value


class UserUpdateSerializer(HypermediaModelSerializer):
    class Meta:
        model = User
        fields = [
            "first_name",
            "last_name",
        ]

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "At least one field must be provided."
            )

        return attrs


class MeUpdateSerializer(HypermediaModelSerializer):
    class Meta:
        model = User
        fields = [
            "first_name",
            "last_name",
        ]

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "At least one field must be provided."
            )

        return attrs


class UserReadSerializer(HypermediaModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "date_joined",
        ]
        read_only_fields = fields
