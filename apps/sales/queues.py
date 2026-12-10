"""Colas de pedidos que comparten el inicio «Hoy» (M10-07) y la lista de pedidos (M10-08).

Un número del inicio y la lista a la que lleva usan SIEMPRE estas mismas funciones: así coinciden.
"""

from datetime import datetime, time

from django.db.models import QuerySet
from django.utils import timezone

from . import payments, states

# Pedidos que todavía hay que despachar: son los que tienen un límite que importa.
PENDING_DISPATCH = [states.NEW, states.PREPARING, states.READY, states.AWAITING_CUSTOMER]
LIMIT_CHOICES = {"vencidos": "Límite vencido", "hoy": "Vencen hoy"}


def end_of_today(now=None):
    tz = timezone.get_current_timezone()
    today = timezone.localtime(now or timezone.now(), tz).date()
    return timezone.make_aware(datetime.combine(today, time.max), tz)


def overdue(qs: QuerySet, now=None) -> QuerySet:
    """Pedidos por despachar cuyo límite ya pasó."""
    return qs.filter(status__in=PENDING_DISPATCH, deadline__lt=now or timezone.now())


def due_today(qs: QuerySet, now=None) -> QuerySet:
    """Pedidos por despachar con límite hoy o antes (los vencidos también hay que despacharlos hoy)."""
    return qs.filter(status__in=PENDING_DISPATCH, deadline__lte=end_of_today(now))


def apply_limit(qs: QuerySet, value: str, now=None) -> QuerySet:
    if value == "vencidos":
        return overdue(qs, now)
    if value == "hoy":
        return due_today(qs, now)
    return qs


def unpaid_open(qs: QuerySet) -> QuerySet:
    """Pedidos sin despachar que todavía no se cobraron."""
    return qs.filter(status__in=states.OPEN).exclude(payments.paid_q())
