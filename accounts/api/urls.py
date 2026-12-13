from django.urls import path

from accounts.api.views import (
    UserListCreateView,
    UserDetailView,
    UserActivationView,
    UserDeactivationView,
    CurrentUserView,
    CurrentUserPasswordView,
    LoginView,
    RefreshTokenView,
)


urlpatterns = [
    # Authentication
    path("token/", LoginView.as_view(), name="token"),
    path("token/refresh/", RefreshTokenView.as_view(), name="token-refresh"),

    # Current user
    path("me/", CurrentUserView.as_view(), name="current-user"),
    path("me/password/", CurrentUserPasswordView.as_view(), name="current-user-password"),

    # User management
    path("users/", UserListCreateView.as_view(), name="user-list-create"),
    path("users/<int:user_id>/", UserDetailView.as_view(), name="user-detail"),
    path("users/<int:user_id>/activate/", UserActivationView.as_view(), name="user-activate"),
    path("users/<int:user_id>/deactivate/", UserDeactivationView.as_view(), name="user-deactivate"),
]