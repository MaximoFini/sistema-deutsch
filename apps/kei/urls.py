from django.urls import path

from . import views

app_name = "kei"
urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("mantenimiento/", views.MaintenanceView.as_view(), name="maintenance"),
    path("usuarios/", views.UserListView.as_view(), name="users"),
    path("usuarios/nuevo/", views.UserCreateView.as_view(), name="user_create"),
    path("usuarios/<int:pk>/enlace/", views.AccessLinkView.as_view(), name="access_link"),
    path("usuarios/<int:pk>/activo/", views.UserToggleView.as_view(), name="user_toggle"),
]
