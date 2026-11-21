"""Chequeos de Django del sistema de diseño (M10-04).

core.W001: una plantilla del panel con más de una acción primaria. «Una sola acción primaria por
pantalla» es regla de la guía; acá se avisa en desarrollo (DEBUG) para que no se cuele. En producción
no corre, así no frena el `check --deploy` del CI.
"""

import re
from pathlib import Path

from django.conf import settings
from django.core.checks import Warning, register

PRIMARY = re.compile(r'ui-btn--primary|variant="primary"')
ALLOW_MARK = "ui:permite-varias-primarias"


def templates_with_many_primaries(base: Path | None = None) -> list[tuple[str, int]]:
    base = base or Path(settings.BASE_DIR) / "templates"
    found = []
    for path in sorted(base.rglob("*.html")):
        rel = path.relative_to(base).as_posix()
        if rel.startswith(("ui/components/", "store/")):
            continue  # los componentes definen la clase; la tienda tiene su propia guía
        text = path.read_text(encoding="utf-8")
        if ALLOW_MARK in text:
            continue
        n = len(PRIMARY.findall(text))
        if n > 1:
            found.append((rel, n))
    return found


@register()
def one_primary_action(app_configs, **kwargs):
    if not settings.DEBUG:
        return []
    return [
        Warning(
            f"{rel} tiene {n} acciones primarias.",
            hint="La guía pide una sola acción primaria por pantalla (/estilo/). Pasá las demás a "
            "secundarias, o marcá la plantilla con {# ui:permite-varias-primarias #} si es a propósito.",
            id="core.W001",
        )
        for rel, n in templates_with_many_primaries()
    ]
