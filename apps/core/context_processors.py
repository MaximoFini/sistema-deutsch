from django.conf import settings
from django.utils.functional import SimpleLazyObject


def panel(request):
    """Datos comunes del panel: entorno, preferencias de pantalla y navegación.

    Todo es perezoso: la tienda mayorista y las páginas sin sesión no pagan nada por esto.
    """
    from apps.accounts.models import preference_for

    from .navigation import Navigation

    user = getattr(request, "user", None)
    session = getattr(request, "session", None)
    pref = SimpleLazyObject(lambda: preference_for(user, session))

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
        "nav": SimpleLazyObject(lambda: Navigation(user, request.path)),
    }
