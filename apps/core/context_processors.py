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

    def role_name():
        """Nombre del rol para mostrar en el menú de usuario. Se guarda en la sesión: así no suma una
        consulta por página (los presupuestos de tests/test_rendimiento.py las cuentan)."""
        if not getattr(user, "is_authenticated", False):
            return ""
        data = session.get("ui_role") if session is not None else None
        if isinstance(data, dict) and data.get("user") == user.pk:
            return data["name"]
        role = user.role
        name = role.name if role else ""
        if session is not None:
            session["ui_role"] = {"user": user.pk, "name": name}
        return name

    return {
        "ui_role": role_name,  # función: la plantilla la llama
        "ENVIRONMENT_NAME": settings.ENVIRONMENT_NAME,
        "ui_pref": pref,
        "ui_layout": layout,  # función: la plantilla la llama al resolver {% extends ui_layout %}
        "nav": SimpleLazyObject(lambda: Navigation(user, request.path)),
    }
