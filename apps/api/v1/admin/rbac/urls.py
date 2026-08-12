from django.urls import path

from . import views

urlpatterns = [
    path("modules/", views.ModuleListAPIView.as_view(), name="rbac_modules"),
    path("me/", views.MyPermissionsAPIView.as_view(), name="rbac_me"),
    path("role-defaults/", views.RoleDefaultsAPIView.as_view(), name="rbac_role_defaults"),
    path(
        "users/<int:pk>/permissions/",
        views.UserPermissionsAPIView.as_view(),
        name="rbac_user_permissions",
    ),
    path(
        "users/<int:pk>/permissions/reset/",
        views.UserPermissionsResetAPIView.as_view(),
        name="rbac_user_permissions_reset",
    ),
    path(
        "users/<int:pk>/roles/",
        views.UserRolesAPIView.as_view(),
        name="rbac_user_roles",
    ),
]
