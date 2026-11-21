"""Sistema de diseño del panel (M10-04, DDEV-72).

Fuente de verdad en Python de lo que el CSS no puede probar solo:
- los pares texto/fondo declarados y el contraste mínimo que tienen que cumplir (los valores salen
  de `static/brand/tokens.css`, así el test mide lo que de verdad se publica);
- el chip de cada estado de pedido (ícono + texto + tono: nunca solo color);
- los tonos y para qué se reserva cada uno.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

TOKENS_PATH = Path(settings.BASE_DIR) / "static" / "brand" / "tokens.css"

# Tonos de chip y mensaje. El rojo («danger») está reservado: vencido, error bloqueante y acción
# destructiva. Ningún estado de pedido usa «danger».
TONES = {
    "info": "En curso / informativo (azul agua)",
    "success": "Terminado bien (verde)",
    "warning": "Atención: hay que hacer algo hoy (ámbar)",
    "danger": "Crítico: vencido, error bloqueante o acción destructiva (rojo, reservado)",
    "neutral": "Sin acción: cancelado, histórico, inactivo (gris)",
}
RESERVED_RED_USES = ("vencido", "error bloqueante", "acción destructiva")


@dataclass(frozen=True)
class Chip:
    label: str
    tone: str
    icon: str


def status_chip(status: str, historical: bool = False) -> Chip:
    """Chip de un estado de pedido de `sales/states.py`. Un estado desconocido cae en neutro.

    Un pedido histórico (importado, solo lectura) conserva su estado en el texto pero va en gris con
    el ícono de archivo: no pide ninguna acción.
    """
    from apps.sales import states

    label = states.label(status)
    if historical:
        return Chip(label=f"{label} · histórico", tone=HISTORICAL_CHIP.tone, icon=HISTORICAL_CHIP.icon)
    tone, icon = STATUS_CHIPS.get(status, ("neutral", "dot"))
    return Chip(label=label, tone=tone, icon=icon)


STATUS_CHIPS: dict[str, tuple[str, str]] = {
    "new": ("info", "inbox"),
    "preparing": ("info", "box"),
    "ready": ("info", "package-check"),
    "dispatched": ("info", "truck"),
    "ready_for_pickup": ("info", "store"),
    "delivered": ("success", "check"),
    "cancelled": ("neutral", "x"),
    "claim": ("warning", "flag"),
    "awaiting_payment": ("warning", "clock"),
    "awaiting_customer": ("warning", "pause"),
}
HISTORICAL_CHIP = Chip(label="Histórico", tone="neutral", icon="archive")

# Pares texto/fondo que el panel usa. (texto, fondo, mínimo AA). Texto grande y bordes/íconos de
# control piden 3:1; el resto 4,5:1. En alto contraste se exige 7:1 al texto normal (AAA).
CONTRAST_PAIRS: list[tuple[str, str, float]] = [
    ("--brand-ink", "--brand-white", 4.5),
    ("--brand-ink", "--brand-gray-50", 4.5),
    ("--brand-ink", "--brand-water", 4.5),
    ("--brand-ink", "--brand-water-50", 4.5),
    ("--brand-gray-600", "--brand-white", 4.5),
    ("--brand-gray-600", "--brand-gray-50", 4.5),
    ("--brand-blue-text", "--brand-white", 4.5),
    ("--brand-blue-text", "--brand-water-50", 4.5),
    ("--brand-white", "--brand-blue-text", 4.5),
    ("--brand-white", "--brand-blue-dark", 4.5),
    ("--brand-white", "--brand-ink", 4.5),
    ("--brand-water", "--brand-ink", 4.5),
    ("--brand-success", "--brand-success-bg", 4.5),
    ("--brand-warning", "--brand-warning-bg", 4.5),
    ("--brand-danger", "--brand-danger-bg", 4.5),
    ("--brand-danger", "--brand-white", 4.5),
    ("--brand-gray-800", "--brand-gray-200", 4.5),
    ("--brand-blue-text", "--brand-water", 4.5),
    # Bordes de controles y anillo de foco (3:1).
    ("--brand-gray-500", "--brand-white", 3.0),  # borde de inputs del panel (--ui-border-strong)
    ("--brand-blue-dark", "--brand-white", 3.0),
    ("--brand-blue", "--brand-white", 3.0),  # #007DC5: solo logo, bordes y texto grande
]
# Pares que el modo alto contraste tiene que llevar a 7:1.
HIGH_CONTRAST_PAIRS: list[tuple[str, str]] = [
    ("--brand-ink", "--brand-white"),
    ("--brand-gray-600", "--brand-white"),
    ("--brand-gray-600", "--brand-gray-50"),
    ("--brand-blue-text", "--brand-white"),
    ("--brand-white", "--brand-blue-text"),
    ("--brand-success", "--brand-success-bg"),
    ("--brand-warning", "--brand-warning-bg"),
    ("--brand-danger", "--brand-danger-bg"),
    ("--brand-gray-800", "--brand-gray-200"),
    ("--ui-text-muted", "--brand-white"),
]

_DECL = re.compile(r"(--[\w-]+)\s*:\s*([^;]+);")


def _block(css: str, selector: str) -> str:
    start = css.index(selector)
    open_ = css.index("{", start)
    return css[open_ + 1 : css.index("}", open_)]


def read_tokens(high_contrast: bool = False) -> dict[str, str]:
    """Variables de `tokens.css` (con las del modo alto contraste encima si se pide), resueltas a hex."""
    css = re.sub(r"/\*.*?\*/", "", TOKENS_PATH.read_text(encoding="utf-8"), flags=re.S)
    values = dict(_DECL.findall(_block(css, ":root")))
    if high_contrast:
        values.update(_DECL.findall(_block(css, '[data-contrast="high"] {')))
    resolved = {}
    for name in values:
        value, seen = values[name].strip(), set()
        while value.startswith("var(") and value not in seen:
            seen.add(value)
            value = values.get(value[4:-1].strip(), value).strip()
        resolved[name] = value
    return resolved


def _luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    channels = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(fg: str, bg: str) -> float:
    a, b = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)
