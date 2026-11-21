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
