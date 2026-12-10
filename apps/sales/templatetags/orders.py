from django import template

from apps.sales import payments, states
from apps.sales.models import Shipment

register = template.Library()


@register.filter
def status_label(status: str) -> str:
    return states.label(status)


@register.filter
def channel_color(code: str) -> str:
    """El mismo color por canal que en los reportes (M7; M8 suma el violeta de la tienda mayorista)."""
    from apps.reports.queries import color

    return color(code)


@register.filter
def ship_label(method: str) -> str:
    return Shipment.Method(method).label if method in Shipment.Method.values else (method or "—")


@register.filter
def is_paid(order) -> bool:
    return payments.is_paid(order)


@register.filter
def lines_summary(order) -> str:
    lines = list(order.lines.all())
    if not lines:
        return "—"
    qty = lines[0].quantity.normalize() if hasattr(lines[0].quantity, "normalize") else lines[0].quantity
    first = f"{qty:f}× {lines[0].sku_snapshot or lines[0].description_snapshot[:30]}"
    return first + (f" +{len(lines) - 1}" if len(lines) > 1 else "")


@register.filter
def address_text(address) -> str:
    """Domicilio legible para los formatos de TN ({address, number, city…}), ML ({address_line, city:{name}})
    y pedidos manuales."""
    if not isinstance(address, dict):
        return ""
    street = address.get("address_line") or " ".join(
        str(address.get(k) or "") for k in ("address", "number") if address.get(k)
    )
    floor = address.get("floor")
    city = address.get("city")
    if isinstance(city, dict):
        city = city.get("name")
    province = address.get("province")
    if isinstance(province, dict):
        province = province.get("name")
    parts = [
        street + (f" {floor}" if floor else ""),
        address.get("locality"),
        city,
        province,
        address.get("zipcode"),
    ]
    return ", ".join(str(p) for p in parts if p)


@register.simple_tag
def deadline_cell(order, now):
    """Celda «Límite» (M10-08): tiempo relativo para lo que falta despachar, fecha completa al pasar el cursor.

    Rojo solo si ya venció; ámbar si vence en menos de 2 horas. Siempre con ícono y texto, no solo color.
    """
    from datetime import timedelta

    from django.utils import timezone
    from django.utils.html import format_html
    from django.utils.timesince import timesince, timeuntil

    from apps.core.templatetags.ui import icon
    from apps.sales import queues

    deadline = getattr(order, "deadline", None)
    if deadline is None:
        return "—"
    full = timezone.localtime(deadline).strftime("%d/%m/%Y %H:%M")
    if order.status not in queues.PENDING_DISPATCH:
        return format_html('<time datetime="{}" title="{}">{}</time>', deadline.isoformat(), full, full[:-5])
    if deadline < now:
        text, css, glyph = (
            f"venció hace {timesince(deadline, now).split(',')[0]}",
            "ui-limit ui-limit--critical",
            "alert-triangle",
        )
    elif deadline - now <= timedelta(hours=2):
        text, css, glyph = (
            f"vence en {timeuntil(deadline, now).split(',')[0]}",
            "ui-limit ui-limit--soon",
            "clock",
        )
    else:
        text, css, glyph = f"vence en {timeuntil(deadline, now).split(',')[0]}", "ui-limit", "clock"
    return format_html(
        '<time datetime="{}" title="{}" class="{}">{}<span>{}</span></time>',
        deadline.isoformat(),
        full,
        css,
        icon(glyph, "ui-icon ui-icon--sm"),
        text,
    )
