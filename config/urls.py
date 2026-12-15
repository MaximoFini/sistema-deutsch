from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from apps.core.views import health
from apps.integrations.adapters.tiendanube.urls import privacy_urlpatterns as tn_privacy_urlpatterns
from apps.integrations.urls import webhook_urlpatterns
from apps.wholesale.panel_urls import customer_urlpatterns, order_urlpatterns, store_admin_urlpatterns

admin.site.site_header = "Sistema Deutsch · soporte técnico"


def _admin_login(request, extra_context=None):
    """El ingreso al admin pasa por el login del panel (con su bloqueo y su verificación en dos pasos)."""
    from django.shortcuts import redirect
    from django.urls import reverse
    from django.utils.http import urlencode

    return redirect(f"{reverse('accounts:login')}?{urlencode({'next': request.get_full_path()})}")


admin.site.login = _admin_login

urlpatterns = [
    path("health/", health, name="health"),
    path("soporte/", admin.site.urls),  # Django admin: solo superusuarios (Kei)
    path("hooks/tiendanube/privacy/", include((tn_privacy_urlpatterns, "tn_privacy"))),
    path("hooks/", include((webhook_urlpatterns, "hooks"))),
    path("cuenta/", include("apps.accounts.urls")),
    path("plataforma/", include("apps.kei.urls")),
    path("auditoria/", include("apps.audit.urls")),
    path("avisos/", include("apps.alerts.urls")),
    path("pedidos/", include("apps.sales.urls")),
    path("presupuestos/", include("apps.sales.quote_urls")),
    path("remitos/", include("apps.sales.delivery_urls")),
    path("catalogo/", include("apps.catalog.urls")),
    path("etiquetas/", include("apps.labeling.urls")),
    path("stock/", include("apps.inventory.urls")),
    path("contabilidad/", include("apps.accounting.urls")),
    path("tesoreria/", include("apps.treasury.urls")),
    path("compras/", include("apps.purchasing.urls")),
    path("precios/", include("apps.pricing.urls")),
    path("clientes/", include("apps.customers.urls")),
    path("ml/", include("apps.conversations.urls")),
    path("reportes/", include("apps.reports.urls")),
    path("integraciones/tiendanube/", include("apps.integrations.adapters.tiendanube.urls")),
    path("integraciones/mercadolibre/", include("apps.integrations.adapters.mercadolibre.urls")),
    path("integraciones/", include("apps.integrations.urls")),
    path("clientes-mayoristas/", include((customer_urlpatterns, "wholesale_customers"))),
    path("tienda-mayorista/", include((store_admin_urlpatterns, "store_admin"))),
    path("pedidos-mayoristas/", include((order_urlpatterns, "wholesale_orders"))),
    path(settings.WHOLESALE_PATH, include("apps.wholesale.urls")),  # la tienda (M8)
    path("", include("apps.core.urls")),
]

# Errores con la marca de la tienda cuando corresponde (el panel sigue con sus plantillas).
handler404 = "apps.wholesale.errors.page_not_found"
handler403 = "apps.wholesale.errors.permission_denied"
handler500 = "apps.core.errors.server_error"
