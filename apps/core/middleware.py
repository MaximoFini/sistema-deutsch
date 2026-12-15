"""Middlewares de robustez del panel y la tienda."""

from __future__ import annotations


def _clean(value):
    return value.replace("\x00", "") if isinstance(value, str) else value


class StripNullBytesMiddleware:
    """Saca los caracteres nulos (\\x00) de los parámetros de la URL y del formulario.

    PostgreSQL no acepta ese carácter en un texto: una búsqueda con `?q=%00` rompía la pantalla
    con un error 500. Acá se descarta antes de que llegue a una consulta.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        for container in (request.GET, request.POST):
            if not any("\x00" in k or any("\x00" in v for v in container.getlist(k)) for k in container):
                continue
            was_immutable = not container._mutable
            container._mutable = True
            for key in list(container.keys()):
                values = [_clean(v) for v in container.getlist(key)]
                clean_key = _clean(key)
                if clean_key != key:
                    container.pop(key)
                container.setlist(clean_key, values)
            container._mutable = not was_immutable
        return self.get_response(request)
