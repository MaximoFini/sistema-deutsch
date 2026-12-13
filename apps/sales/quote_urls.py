from django.urls import path

from . import quote_views as v

app_name = "quotes"
urlpatterns = [
    path("", v.QuoteListView.as_view(), name="list"),
    path("nuevo/", v.QuoteFormView.as_view(), name="create"),
    path("buscar-cliente/", v.QuoteCustomerSearchView.as_view(), name="customer_search"),
    path("buscar-producto/", v.QuoteProductSearchView.as_view(), name="product_search"),
    path("<int:pk>/", v.QuoteDetailView.as_view(), name="detail"),
    path("<int:pk>/editar/", v.QuoteFormView.as_view(), name="edit"),
    path("<int:pk>/pdf/", v.QuotePdfView.as_view(), name="pdf"),
    path("<int:pk>/<str:action>/", v.QuoteActionView.as_view(), name="action"),
]
