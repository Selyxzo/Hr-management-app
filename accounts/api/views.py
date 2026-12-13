from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from common.api import StrictInputMixin

from accounts.models import User
from accounts.services.user_service import UserService
from accounts.api.serializers import (
    UserCreateSerializer,
    UserUpdateSerializer,
    UserReadSerializer,
    MeUpdateSerializer,
    PasswordChangeSerializer,
)
from accounts.api.permissions import IsHRManager


user_service = UserService()


def handle_service_error(exception):
    if hasattr(exception, "message_dict"):
        raise ValidationError(exception.message_dict)

    raise ValidationError(exception.messages)


class UserListCreateView(APIView):
    permission_classes = [IsAuthenticated, IsHRManager]

    def get(self, request):
        users = user_service.get_all()
        serializer = UserReadSerializer(users, many=True)

        return Response(serializer.data)

    def post(self, request):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            user = user_service.create(**serializer.validated_data)
        except DjangoValidationError as exc:
            handle_service_error(exc)

        return Response(
            UserReadSerializer(user).data,
            status=status.HTTP_201_CREATED
        )


class UserDetailView(APIView):
    permission_classes = [IsAuthenticated, IsHRManager]

    def get(self, request, user_id):
        try:
            user = user_service.get_by_id(user_id)
        except User.DoesNotExist:
            raise NotFound("User not found.")

        return Response(UserReadSerializer(user).data)

    def patch(self, request, user_id):
        serializer = UserUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        try:
            user = user_service.get_by_id(user_id)
            user = user_service.update(user, **serializer.validated_data)
        except User.DoesNotExist:
            raise NotFound("User not found.")
        except DjangoValidationError as exc:
            handle_service_error(exc)

        return Response(UserReadSerializer(user).data)


class UserActivationView(APIView):
    permission_classes = [IsAuthenticated, IsHRManager]

    def post(self, request, user_id):
        try:
            user = user_service.get_by_id(user_id)
            user = user_service.activate(user)
        except User.DoesNotExist:
            raise NotFound("User not found.")
        except DjangoValidationError as exc:
            handle_service_error(exc)

        return Response(UserReadSerializer(user).data)


class UserDeactivationView(APIView):
    permission_classes = [IsAuthenticated, IsHRManager]

    def post(self, request, user_id):
        try:
            user = user_service.get_by_id(user_id)
            user = user_service.deactivate(
                user,
                actor=request.user
            )
        except User.DoesNotExist:
            raise NotFound("User not found.")
        except DjangoValidationError as exc:
            handle_service_error(exc)

        return Response(UserReadSerializer(user).data)


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserReadSerializer(request.user).data)

    def patch(self, request):
        serializer = MeUpdateSerializer(
            instance=request.user,
            data=request.data,
            partial=True
        )
        serializer.is_valid(raise_exception=True)

        update_data = dict(serializer.validated_data)
        update_data.pop("current_password", None)
        try:
            user = user_service.update(
                request.user,
                **update_data
            )
        except DjangoValidationError as exc:
            handle_service_error(exc)

        return Response(UserReadSerializer(user).data)


class CurrentUserPasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PasswordChangeSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        return Response({"detail": "Password updated."})


class StrictTokenObtainPairSerializer(StrictInputMixin, TokenObtainPairSerializer):
    pass


class StrictTokenRefreshSerializer(StrictInputMixin, TokenRefreshSerializer):
    pass


class LoginView(TokenObtainPairView):
    permission_classes = []
    serializer_class = StrictTokenObtainPairSerializer


class RefreshTokenView(TokenRefreshView):
    permission_classes = []
    serializer_class = StrictTokenRefreshSerializer
