"""Etiqueta con QR (60 x 40 mm por defecto) y PDF por lotes.

Se dibuja en un lienzo base de 60 x 40 mm y se escala al tamaño elegido, así el contenido no cambia
con la medida. El QR lleva solo el código (`DEU-000123`).
"""

from __future__ import annotations

import io
from collections.abc import Iterable

from reportlab.graphics.barcode import qrencoder
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as rl_canvas

from .models import LabelSize, PlacementRule, VariantCode

FONT = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
BASE_W = 60 * mm
BASE_H = 40 * mm
QR_SIDE = 20 * mm  # lado del QR sin el margen blanco
QUIET = 3 * mm  # margen blanco alrededor del QR
PAD = 2 * mm
STRIP_H = 8.4 * mm
NAME_SIZES = (8, 7, 6.5)
SMALL_NAME_SIZE = 6  # último recurso: tres líneas
ATTR_ORDER = ("Talle", "Color", "Modelo")


def _ascii(text: str) -> str:
    """Helvetica (WinAnsi) cubre acentos y la ñ; lo demás se reemplaza por «?»."""
    return "".join(ch if ch.encode("cp1252", "ignore") else "?" for ch in (text or ""))


def fit_name(text: str, max_width: float, max_lines: int = 2) -> tuple[list[str], float, bool]:
    """Líneas y tamaño de letra para que el nombre entre. Primero dos líneas con letra de 8, 7 y 6,5 pt;
    si no entra, tres líneas con 6 pt (para no perder el color o el modelo que suele ir al final del
    nombre); si tampoco, corta con «...». Devuelve (líneas, tamaño, recortado)."""
    text = _ascii(" ".join((text or "").split()))
    for size in NAME_SIZES:
        lines = simpleSplit(text, FONT_BOLD, size, max_width)
        if len(lines) <= max_lines:
            return lines, size, False
    size, limit = SMALL_NAME_SIZE, max_lines + 1
    lines = simpleSplit(text, FONT_BOLD, size, max_width)
    if len(lines) <= limit:
        return lines, size, False
    head, rest = lines[: limit - 1], " ".join(lines[limit - 1 :])
    last = rest
    while last and stringWidth(last + "...", FONT_BOLD, size) > max_width:
        last = last[:-1]
    return [*head, last.rstrip() + "..."], size, True


def _fit_one_line(text: str, font: str, size: float, max_width: float) -> str:
    text = _ascii(text)
    if stringWidth(text, font, size) <= max_width:
        return text
    while text and stringWidth(text + "...", font, size) > max_width:
        text = text[:-1]
    return text.rstrip() + "..."


def attribute_pairs(attributes: dict) -> list[tuple[str, str]]:
    if not isinstance(attributes, dict):
        return []
    attrs = {str(k): str(v) for k, v in attributes.items() if str(v).strip()}
    ordered = [(k, attrs.pop(k)) for k in ATTR_ORDER if k in attrs]
    return ordered + sorted(attrs.items())


def attribute_line(attributes: dict) -> str:
    return " · ".join(f"{k}: {v}" for k, v in attribute_pairs(attributes))


def qr_matrix(code: str) -> list[list[bool]]:
    qr = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    qr.addData(code)
    qr.make()
    n = qr.getModuleCount()
    return [[bool(qr.isDark(r, c)) for c in range(n)] for r in range(n)]


def _draw_qr(c, code: str, x: float, y_top: float) -> None:
    """QR de `QR_SIDE` con su margen blanco; (x, y_top) es la esquina superior izquierda del margen."""
    box = QR_SIDE + 2 * QUIET
    c.setFillColorRGB(1, 1, 1)
    c.rect(x, y_top - box, box, box, stroke=0, fill=1)
    matrix = qr_matrix(code)
    n = len(matrix)
    module = QR_SIDE / n
    c.setFillColorRGB(0, 0, 0)
    for r, row in enumerate(matrix):
        col = 0
        while col < n:  # se juntan las celdas oscuras de una fila en un solo rectángulo (sin costuras)
            if not row[col]:
                col += 1
                continue
            start = col
            while col < n and row[col]:
                col += 1
            c.rect(
                x + QUIET + start * module,
                y_top - QUIET - (r + 1) * module,
                (col - start) * module,
                module,
                stroke=0,
                fill=1,
            )


def _draw_label(c, row: VariantCode, placement: str) -> None:
    variant = row.variant
    product = variant.product
    c.setStrokeColorRGB(0, 0, 0)
    c.setFillColorRGB(0, 0, 0)
    c.setLineWidth(0.5)
    _draw_qr(c, row.code, PAD, BASE_H - PAD)

    tx = PAD + QR_SIDE + 2 * QUIET + 2 * mm
    tw = BASE_W - tx - PAD
    top = BASE_H - PAD
    lines, size, _cut = fit_name(product.name, tw)
    y = top - size
    c.setFont(FONT_BOLD, size)
    for line in lines:
        c.drawString(tx, y, line)
        y -= size * 1.15
    attr = attribute_line(variant.attributes)
    y -= 1.5 * mm
    if attr:
        asize = 8.5
        while asize > 6.5 and stringWidth(_ascii(attr), FONT_BOLD, asize) > tw:
            asize -= 0.5
        c.setFont(FONT_BOLD, asize)
        c.drawString(tx, y - asize * 0.2, _fit_one_line(attr, FONT_BOLD, asize, tw))
        y -= asize * 1.25 + 1 * mm
    c.setFont(FONT, 6.5)
    c.drawString(tx, y - 5, _fit_one_line(f"SKU {variant.sku}", FONT, 6.5, tw))
    y -= 6.5 * 1.25 + 1.5 * mm
    c.setFont("Courier-Bold", 10)
    c.drawString(tx, y - 7, row.code)

    # Franja «Pegar en»
    c.line(0, STRIP_H, BASE_W, STRIP_H)
    values = [v for _, v in attribute_pairs(variant.attributes)]
    suffix = f" · {' · '.join(values)}" if values else ""
    suffix_w = stringWidth(_ascii(suffix), FONT_BOLD, 6.5)
    head = _fit_one_line(
        product.name, FONT_BOLD, 6.5, BASE_W - 2 * PAD - stringWidth("Pegar en: ", FONT, 6.5) - suffix_w
    )
    first = f"{head}{_ascii(suffix)}"
    base = STRIP_H - 3.3 * mm if placement else STRIP_H / 2 - 2.2
    c.setFont(FONT, 6.5)
    c.drawString(PAD, base, "Pegar en: ")
    c.setFont(FONT_BOLD, 6.5)
    c.drawString(PAD + stringWidth("Pegar en: ", FONT, 6.5), base, first)
    if placement:
        c.setFont(FONT, 6.5)
        c.drawString(PAD, base - 3.3 * mm, _fit_one_line(f"Lugar: {placement}", FONT, 6.5, BASE_W - 2 * PAD))


def sort_key(row: VariantCode):
    p = row.variant.product
    return (p.category or "~", p.name.lower(), row.variant.sku)


def build_labels_pdf(rows: Iterable[VariantCode], size: LabelSize) -> bytes:
    """Una etiqueta por página, ordenadas por categoría, producto y variante."""
    ordered = sorted(rows, key=sort_key)
    placements = dict(PlacementRule.objects.values_list("category", "text"))
    width, height = size.width_mm * mm, size.height_mm * mm
    scale = min(width / BASE_W, height / BASE_H)
    buffer = io.BytesIO()
    c = rl_canvas.Canvas(buffer, pagesize=(width, height))
    c.setTitle("Etiquetas QR")
    for row in ordered:
        c.saveState()
        c.translate((width - BASE_W * scale) / 2, (height - BASE_H * scale) / 2)
        c.scale(scale, scale)
        _draw_label(c, row, placements.get(row.variant.product.category, ""))
        c.restoreState()
        c.showPage()
    c.save()
    return buffer.getvalue()


def truncated_names(names: Iterable[str]) -> list[str]:
    """Nombres que no entran en dos líneas ni con la letra más chica (para revisarlos)."""
    width = BASE_W - (PAD + QR_SIDE + 2 * QUIET + 2 * mm) - PAD
    return [n for n in names if fit_name(n, width)[2]]
