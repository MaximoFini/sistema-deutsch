"""Etiquetas del sistema de diseño del panel (M10-04): íconos, chips de estado y campos de formulario.

Uso: `{% load ui %}` y después `{% icon "truck" %}`, `{% status_chip order.status %}`,
`{% ui_field form.email %}`, `{% form_errors form %}`. Los demás componentes son plantillas en
`templates/ui/components/` que se usan con `{% include ... with ... %}` (ver /estilo/).
"""

from decimal import Decimal, InvalidOperation

from django import forms, template
from django.utils.formats import number_format
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from apps.core import design
from apps.core.icons import ICONS

register = template.Library()


@register.simple_tag
def icon(name: str, css: str = "ui-icon", label: str = ""):
    """SVG en línea. Sin `label` es decorativo (aria-hidden); con `label` lo lee el lector de pantalla."""
    body = ICONS.get(name, ICONS["dot"])
    aria = format_html('role="img" aria-label="{}"', label) if label else mark_safe('aria-hidden="true"')
    return format_html(
        '<svg class="{}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round" focusable="false" {}>{}</svg>',
        css,
        aria,
        mark_safe(body),  # noqa: S308 - trazos fijos del sistema, sin datos de usuario
    )


@register.inclusion_tag("ui/components/chip.html")
def status_chip(status: str, historical: bool = False, size: str = ""):
    """Chip de un estado de pedido: ícono + texto + color (nunca solo color)."""
    chip = design.status_chip(status, historical=bool(historical))
    return {"label": chip.label, "tone": chip.tone, "icon": chip.icon, "size": size}


@register.inclusion_tag("ui/components/chip.html")
def chip(label: str, tone: str = "neutral", icon: str = "dot", size: str = ""):
    if tone not in design.TONES:
        tone = "neutral"
    return {"label": label, "tone": tone, "icon": icon, "size": size}


@register.inclusion_tag("ui/components/field.html")
def ui_field(field, help_text: str = ""):
    """Campo con etiqueta, ayuda y error enlazados al control (aria-describedby / aria-invalid)."""
    help_text = help_text or getattr(field, "help_text", "")
    described = [f"{field.auto_id}-help"] if help_text else []
    attrs = {}
    widget = field.field.widget
    current = widget.attrs.get("class", "")
    if "ui-" not in current:  # el control toma el estilo del sistema si el formulario no lo trae
        if isinstance(widget, forms.CheckboxInput):
            base = "ui-check"
        elif isinstance(widget, forms.Textarea):
            base = "ui-textarea"
        else:
            base = "ui-input"
        attrs["class"] = f"{current} {base}".strip()
    if field.errors:
        described.append(f"{field.auto_id}-error")
        attrs["aria-invalid"] = "true"
    if described:
        attrs["aria-describedby"] = " ".join(described)
    return {"field": field, "help_text": help_text, "widget": field.as_widget(attrs=attrs)}


@register.inclusion_tag("ui/components/error_summary.html")
def form_errors(form):
    return {"form": form}


@register.filter
def get_item(obj, key):
    try:
        return obj[key]
    except (KeyError, TypeError, IndexError):
        return getattr(obj, str(key), "")


@register.filter
def money(value):
    """Importe en pesos con formato argentino: $1.234,56; los negativos van como -$1.234,56."""
    if value in (None, ""):
        return ""
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return ""
    text = number_format(abs(amount), 2, use_l10n=True, force_grouping=True)
    return f"-${text}" if amount < 0 else f"${text}"
