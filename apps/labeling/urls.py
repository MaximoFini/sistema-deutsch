from django.urls import path

from . import views

app_name = "labeling"
urlpatterns = [
    path("", views.LabelListView.as_view(), name="list"),
    path("generar/", views.GenerateView.as_view(), name="generate"),
    path("pdf/", views.PdfView.as_view(), name="pdf"),
    path("variante/<int:pk>/reimprimir/", views.ReprintView.as_view(), name="reprint"),
    path("ajustes/", views.SettingsView.as_view(), name="settings"),
    path("escanear/", views.ScanView.as_view(), name="scan"),
    path("api/resolver/", views.ResolveView.as_view(), name="resolve"),
    path("api/verificar/", views.VerifyView.as_view(), name="verify"),
]
