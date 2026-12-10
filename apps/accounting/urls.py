from django.urls import path

from . import views

app_name = "accounting"
urlpatterns = [
    path("diario/", views.LedgerView.as_view(), name="ledger"),
    path("plan-de-cuentas/", views.AccountListView.as_view(), name="accounts"),
    path("plan-de-cuentas/nueva/", views.AccountFormView.as_view(), name="account_create"),
    path("plan-de-cuentas/<int:pk>/", views.AccountFormView.as_view(), name="account_edit"),
    path("cuentas-por-rol/", views.RolesView.as_view(), name="roles"),
    path("pendientes/", views.PendingView.as_view(), name="pending"),
    path("asiento-manual/", views.ManualEntryView.as_view(), name="manual_entry"),
    path(
        "asiento-manual/<int:pk>/borrar/", views.ManualEntryDeleteView.as_view(), name="manual_entry_delete"
    ),
    path("centros-de-costo/", views.CostCenterView.as_view(), name="cost_centers"),
    path(
        "centros-de-costo/<int:pk>/borrar/", views.CostCenterDeleteView.as_view(), name="cost_center_delete"
    ),
    path("fechas/", views.SettingsView.as_view(), name="settings"),
]
