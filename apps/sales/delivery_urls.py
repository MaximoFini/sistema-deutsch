from django.urls import path

from . import delivery_views as v

app_name = "remitos"
urlpatterns = [
    path("", v.DeliveryNoteListView.as_view(), name="list"),
    path("nuevo/", v.DeliveryNoteCreateView.as_view(), name="create"),
    path("<int:pk>/", v.DeliveryNoteDetailView.as_view(), name="detail"),
    path("<int:pk>/editar/", v.DeliveryNoteEditView.as_view(), name="edit"),
    path("<int:pk>/anular/", v.DeliveryNoteVoidView.as_view(), name="void"),
    path("<int:pk>/pdf/", v.DeliveryNotePdfView.as_view(), name="pdf"),
]
