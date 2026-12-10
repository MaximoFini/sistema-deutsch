from django.urls import path

from . import views

app_name = "pricing"
urlpatterns = [
    path("costos/", views.CostListView.as_view(), name="costs"),
    path("costos/<int:pk>/", views.VariantPricingView.as_view(), name="variant"),
    path("listas/", views.ListsView.as_view(), name="lists"),
    path("aumento-masivo/", views.MassUpdateView.as_view(), name="mass_update"),
]
