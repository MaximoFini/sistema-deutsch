from django.urls import path

from . import views

app_name = "customers"
urlpatterns = [
    path("", views.CustomerListView.as_view(), name="list"),
    path("nuevo/", views.CustomerCreateView.as_view(), name="create"),
    path("<int:pk>/", views.CustomerFormView.as_view(), name="edit"),
]
