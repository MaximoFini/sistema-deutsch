from django.urls import path

from . import views

app_name = "inventory"
urlpatterns = [
    path("depositos/", views.WarehouseListView.as_view(), name="warehouses"),
    path("depositos/nuevo/", views.WarehouseFormView.as_view(), name="warehouse_create"),
    path("depositos/<int:pk>/", views.WarehouseFormView.as_view(), name="warehouse_edit"),
    path("depositos/<int:pk>/activo/", views.WarehouseToggleView.as_view(), name="warehouse_toggle"),
    path("ajustes/", views.AdjustView.as_view(), name="adjust"),
    path("transferencias/", views.TransferView.as_view(), name="transfer"),
    path("transferencias/<int:pk>/remito/", views.TransferPdfView.as_view(), name="transfer_pdf"),
]
