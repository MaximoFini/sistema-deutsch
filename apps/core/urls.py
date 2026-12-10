from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("buscar/", views.SearchView.as_view(), name="search"),
    path("estilo/", views.StyleGuideView.as_view(), name="style"),
    path("metricas/", views.UsageView.as_view(), name="usage"),
    path("empresa/", views.CompanyView.as_view(), name="company"),
]
