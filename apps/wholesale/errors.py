"""Páginas de error con la marca de la tienda cuando el pedido es de la tienda (ruta o dominio propio)."""

from django.shortcuts import render

from apps.core import errors as panel_errors

from .lockout import is_store_request


def page_not_found(request, exception=None):
    if is_store_request(request):
        return render(request, "store/404.html", status=404)
    return panel_errors.page_not_found(request, exception)


def permission_denied(request, exception=None):
    if is_store_request(request):
        return render(request, "store/403.html", status=403)
    return panel_errors.permission_denied(request, exception)


def server_error(request):
    return panel_errors.server_error(request)
