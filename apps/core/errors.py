"""Páginas de error del panel con código de referencia (M10-06, DDEV-76).

Cada error explica qué pasó y qué hacer, y trae un código corto que la persona le pasa a Maico: con ese
código se encuentra la línea del registro. Las plantillas de error traen el marcador `__CODIGO__` y se
reemplaza acá, así la página 500 sigue siendo estática (no usa base de datos, sesión ni contexto).
"""

import logging
import secrets

from django.views import defaults

logger = logging.getLogger("apps.core.errors")
PLACEHOLDER = b"__CODIGO__"


def new_code() -> str:
    """Seis caracteres sin letras que se confundan (sin 0, O, 1, I): fácil de dictar por teléfono."""
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    return "".join(secrets.choice(alphabet) for _ in range(6))


def _with_code(response, request, status: int, level: int):
    code = new_code()
    user = getattr(request, "user", None)
    logger.log(
        level,
        "Error %s código %s en %s (usuario %s)",
        status,
        code,
        getattr(request, "path", "?"),
        getattr(user, "pk", None),
    )
    response.content = response.content.replace(PLACEHOLDER, code.encode())
    return response


def page_not_found(request, exception=None):
    return _with_code(defaults.page_not_found(request, exception), request, 404, logging.DEBUG)


def permission_denied(request, exception=None):
    return _with_code(defaults.permission_denied(request, exception), request, 403, logging.INFO)


def server_error(request):
    return _with_code(defaults.server_error(request), request, 500, logging.ERROR)
