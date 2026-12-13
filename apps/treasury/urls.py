from django.urls import path

from . import views

app_name = "treasury"
urlpatterns = [
    path("cuentas/", views.AccountListView.as_view(), name="accounts"),
    path("cuentas/nueva/", views.AccountFormView.as_view(), name="account_create"),
    path("cuentas/<int:pk>/", views.AccountFormView.as_view(), name="account_edit"),
    path("movimientos/", views.MovementListView.as_view(), name="movements"),
    path("movimientos/nuevo/", views.MovementCreateView.as_view(), name="movement_create"),
    path("movimientos/<int:pk>/revertir/", views.MovementRevertView.as_view(), name="movement_revert"),
    path("transferencias/", views.TransferListView.as_view(), name="transfers"),
    path("transferencias/nueva/", views.TransferCreateView.as_view(), name="transfer_create"),
    path("transferencias/<int:pk>/revertir/", views.TransferRevertView.as_view(), name="transfer_revert"),
    path("conceptos/", views.ConceptView.as_view(), name="concepts"),
    path("medios-de-cobro/", views.CollectionRuleView.as_view(), name="collection_rules"),
    path("saldos/", views.BalancesView.as_view(), name="balances"),
    path("extractos/", views.StatementListView.as_view(), name="statements"),
    path("extractos/importar/", views.StatementImportView.as_view(), name="statement_import"),
    path("conciliacion/", views.ReconcileView.as_view(), name="reconcile"),
]
