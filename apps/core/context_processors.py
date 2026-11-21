from django.conf import settings
from django.utils.functional import SimpleLazyObject

LAYOUT_V1 = "ui/layouts/v1.html"
LAYOUT_V2 = "ui/layouts/v2.html"


def panel(request):
    """Datos comunes del panel: entorno, preferencias de pantalla, navegación y qué esqueleto usar.

    Todo es perezoso: la tienda mayorista y las páginas sin sesión no pagan nada por esto.
    """
    from apps.accounts.models import preference_for

    from .navigation import Navigation

    user = getattr(request, "user", None)
    session = getattr(request, "session", None)
    pref = SimpleLazyObject(lambda: preference_for(user, session))

    def layout():
        return LAYOUT_V2 if preference_for(user, session).ui_v2 else LAYOUT_V1

    return {
        "ENVIRONMENT_NAME": settings.ENVIRONMENT_NAME,
        "ui_pref": pref,
        "ui_layout": layout,  # función: la plantilla la llama al resolver {% extends ui_layout %}
        "nav": SimpleLazyObject(lambda: Navigation(user, request.path)),
    }
