from django.urls import path

from .views import (
    CustomLoginView,
    CustomLogoutView,
    HomeView,
    UserCreateView,
    UserListView,
    UserResetPasswordView,
    UserToggleActiveView,
    UserUpdateView,
)

app_name = "accounts"

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("login/", CustomLoginView.as_view(), name="login"),
    path("logout/", CustomLogoutView.as_view(), name="logout"),
    path("users/", UserListView.as_view(), name="user_list"),
    path("users/tambah/", UserCreateView.as_view(), name="user_create"),
    path("users/<int:pk>/edit/", UserUpdateView.as_view(), name="user_update"),
    path("users/<int:pk>/toggle-active/", UserToggleActiveView.as_view(), name="user_toggle_active"),
    path("users/<int:pk>/reset-password/", UserResetPasswordView.as_view(), name="user_reset_password"),
]
