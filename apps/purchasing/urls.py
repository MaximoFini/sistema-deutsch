from django.urls import path

from . import order_views, views

app_name = "purchasing"
urlpatterns = [
    path("proveedores/", views.SupplierListView.as_view(), name="suppliers"),
    path("proveedores/nuevo/", views.SupplierFormView.as_view(), name="supplier_create"),
    path("proveedores/importar/", views.SupplierImportView.as_view(), name="supplier_import"),
    path("proveedores/<int:pk>/", views.SupplierDetailView.as_view(), name="supplier_detail"),
    path("proveedores/<int:pk>/editar/", views.SupplierFormView.as_view(), name="supplier_edit"),
    path("proveedores/<int:pk>/borrar/", views.SupplierDeleteView.as_view(), name="supplier_delete"),
    path("categorias/", views.CategoryView.as_view(), name="categories"),
    path("", views.PurchaseListView.as_view(), name="purchases"),
    path("nueva/", views.PurchaseFormView.as_view(), name="purchase_create"),
    path("buscar-producto/", views.ProductSearchView.as_view(), name="product_search"),
    path("historial/", views.HistoryView.as_view(), name="history"),
    path("<int:pk>/", views.PurchaseDetailView.as_view(), name="purchase_detail"),
    path("<int:pk>/editar/", views.PurchaseFormView.as_view(), name="purchase_edit"),
    path("<int:pk>/anular/", views.PurchaseVoidView.as_view(), name="purchase_void"),
    path("<int:pk>/adjunto/", views.PurchaseAttachmentView.as_view(), name="purchase_attachment"),
    path("ordenes/", order_views.OrderListView.as_view(), name="orders"),
    path("ordenes/nueva/", order_views.OrderFormView.as_view(), name="order_create"),
    path("ordenes/<int:pk>/", order_views.OrderDetailView.as_view(), name="order_detail"),
    path("ordenes/<int:pk>/editar/", order_views.OrderFormView.as_view(), name="order_edit"),
    path("ordenes/<int:pk>/cancelar/", order_views.OrderCancelView.as_view(), name="order_cancel"),
    path("ordenes/<int:pk>/pdf/", order_views.OrderPdfView.as_view(), name="order_pdf"),
    path("ordenes/<int:pk>/exportar/", order_views.OrderExportView.as_view(), name="order_export"),
]
