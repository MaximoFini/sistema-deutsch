"""Documento de presentación de las etiquetas QR, con la marca de Deutsch.

Muestra una etiqueta por variante (no una por unidad): cada una se pega en todas las unidades de esa
variante, así que la cantidad real de etiquetas físicas es esa etiqueta multiplicada por el stock.
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from reportlab.lib.colors import HexColor, white
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas as rl_canvas

from apps.labeling import pdf
from apps.labeling.models import PlacementRule, VariantCode

ASSETS = Path(__file__).resolve().parents[2] / "assets"
BLUE, INK, WATER, WATER50, GRAY = (
    HexColor(h) for h in ("#007DC5", "#231F20", "#CBE6F5", "#F4FAFE", "#5B6670")
)
W, H = 210 * mm, 297 * mm
MARGIN = 15 * mm
FONT, BOLD = "Helvetica", "Helvetica-Bold"


class Doc:
    def __init__(self, path: str, today: date):
        self.c = rl_canvas.Canvas(path, pagesize=(W, H))
        self.c.setTitle("Etiquetas QR · Deutsch")
        self.c.setAuthor("Deutsch")
        self.today = today
        self.page = 0

    def footer(self):
        c = self.c
        c.setStrokeColor(BLUE)
        c.setLineWidth(1.2)
        c.line(MARGIN, 14 * mm, W - MARGIN, 14 * mm)
        c.setFillColor(GRAY)
        c.setFont(FONT, 8)
        c.drawString(MARGIN, 9.5 * mm, "Deutsch · Etiquetas QR por variante")
        c.drawRightString(W - MARGIN, 9.5 * mm, f"{self.page}")

    def new_page(self, footer=True):
        if self.page:
            self.c.showPage()
        self.page += 1
        if footer:
            self.footer()

    def title(self, text, sub=None, y=H - 28 * mm):
        c = self.c
        c.setFillColor(INK)
        c.setFont(BOLD, 22)
        c.drawString(MARGIN, y, text)
        c.setFillColor(BLUE)
        c.rect(MARGIN, y - 4 * mm, 18 * mm, 1.4 * mm, stroke=0, fill=1)
        if sub:
            c.setFillColor(GRAY)
            c.setFont(FONT, 10.5)
            for i, line in enumerate(simpleSplit(sub, FONT, 10.5, W - 2 * MARGIN)):
                c.drawString(MARGIN, y - 11 * mm - i * 5 * mm, line)

    def paragraph(self, text, x, y, width, size=10.5, color=INK, font=FONT, leading=1.35):
        c = self.c
        c.setFillColor(color)
        c.setFont(font, size)
        for line in simpleSplit(text, font, size, width):
            c.drawString(x, y, line)
            y -= size * leading
        return y

    def label(self, row, placement, x, y, scale=1.0, border=True):
        """Dibuja la etiqueta con su esquina inferior izquierda en (x, y)."""
        c = self.c
        c.saveState()
        c.translate(x, y)
        c.scale(scale, scale)
        _clip = c.beginPath()
        _clip.rect(0, 0, pdf.BASE_W, pdf.BASE_H)
        c.clipPath(_clip, stroke=0, fill=0)
        c.setFillColor(white)
        c.rect(0, 0, pdf.BASE_W, pdf.BASE_H, stroke=0, fill=1)
        pdf._draw_label(c, row, placement)
        c.restoreState()
        if border:
            c.saveState()
            c.setStrokeColor(HexColor("#9AA3AB"))
            c.setLineWidth(0.4)
            c.rect(x, y, pdf.BASE_W * scale, pdf.BASE_H * scale, stroke=1, fill=0)
            c.restoreState()


def cover(doc: Doc, stats: dict):
    c = doc.c
    doc.new_page(footer=False)
    c.setFillColor(BLUE)
    c.rect(0, H - 120 * mm, W, 120 * mm, stroke=0, fill=1)
    logo = ImageReader(str(ASSETS / "deutsch-logo-blanco.png"))
    c.drawImage(logo, MARGIN, H - 38 * mm, width=62 * mm, height=62 * mm * 294 / 997, mask="auto")
    c.setFillColor(white)
    c.setFont(BOLD, 34)
    c.drawString(MARGIN, H - 72 * mm, "Etiquetas QR")
    c.setFont(FONT, 16)
    c.drawString(MARGIN, H - 83 * mm, "Un código propio para cada producto y variante")
    c.setFont(FONT, 10.5)
    c.drawString(MARGIN, H - 106 * mm, f"Presentación del sistema · {doc.today.strftime('%d/%m/%Y')}")
    cards = [
        (stats["variants"], "variantes con su QR"),
        (stats["products"], "productos"),
        (stats["categories"], "categorías"),
    ]
    cw, gap = (W - 2 * MARGIN - 2 * 6 * mm) / 3, 6 * mm
    for i, (n, label) in enumerate(cards):
        x = MARGIN + i * (cw + gap)
        c.setFillColor(WATER50)
        c.setStrokeColor(WATER)
        c.roundRect(x, H - 165 * mm, cw, 30 * mm, 3 * mm, stroke=1, fill=1)
        c.setFillColor(BLUE)
        c.setFont(BOLD, 28)
        c.drawString(x + 6 * mm, H - 150 * mm, f"{n:,}".replace(",", "."))
        c.setFillColor(GRAY)
        c.setFont(FONT, 10)
        c.drawString(x + 6 * mm, H - 158 * mm, label)
    y = doc.paragraph(
        "Este documento muestra cómo va a quedar el etiquetado del depósito. Cada variante del catálogo "
        "(por ejemplo, una remera en talle L y color celeste) tiene un único código QR. Al final se ve una "
        "etiqueta por cada una.",
        MARGIN,
        H - 190 * mm,
        W - 2 * MARGIN,
        size=12,
    )
    doc.paragraph(
        "Importante: se muestra una sola etiqueta por variante, aunque haya varias unidades en stock. "
        "Si de un producto hay 7 unidades, las 7 llevan esta misma etiqueta: la cantidad física de "
        "etiquetas es la que se ve acá multiplicada por el stock.",
        MARGIN,
        y - 6 * mm,
        W - 2 * MARGIN,
        size=12,
        color=BLUE,
        font=BOLD,
    )


def how_it_works(doc: Doc, sample, placement: str):
    c = doc.c
    doc.new_page()
    doc.title("Cómo funciona", "Tres pasos, siempre los mismos, para cada producto que entra al depósito.")
    steps = [
        (
            "1",
            "Cada variante tiene su código",
            "Un producto con talles y colores tiene un código por cada combinación: la remera L celeste y la M celeste son códigos distintos. El código no cambia nunca, aunque cambie el SKU o el nombre.",
        ),
        (
            "2",
            "Se imprime y se pega",
            "La etiqueta dice qué producto es y en qué lugar del envase va. Se pegan las etiquetas producto por producto, ordenadas como salen impresas.",
        ),
        (
            "3",
            "Se escanea con el teléfono",
            "Con la cámara del teléfono se apunta al QR y el sistema muestra al instante qué producto es, con su foto. Así se verifica que cada etiqueta quedó en el producto correcto.",
        ),
    ]
    y = H - 60 * mm
    for n, head, body in steps:
        c.setFillColor(BLUE)
        c.circle(MARGIN + 6 * mm, y - 2 * mm, 6 * mm, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont(BOLD, 14)
        c.drawCentredString(MARGIN + 6 * mm, y - 6.2 * mm, n)
        c.setFillColor(INK)
        c.setFont(BOLD, 13)
        c.drawString(MARGIN + 17 * mm, y, head)
        y = doc.paragraph(body, MARGIN + 17 * mm, y - 6 * mm, W - 2 * MARGIN - 17 * mm)
        y -= 9 * mm

    doc.title("Qué dice cada etiqueta", y=y - 4 * mm)
    scale = 2.1
    lw, lh = pdf.BASE_W * scale, pdf.BASE_H * scale
    lx, ly = (W - lw) / 2, y - 14 * mm - lh
    doc.label(sample, placement, lx, ly, scale=scale)
    notes = [
        ("1", "QR", "Contiene solo el código, por ejemplo DEU-000123.", (27, 34.5)),
        ("2", "Producto", "El nombre, en hasta dos líneas (tres si es muy largo).", (57, 35.5)),
        ("3", "Variante", "Talle y color, tal cual están cargados.", (57, 29)),
        ("4", "SKU y código", "Para leerlos a simple vista.", (57, 22)),
        ("5", "Pegar en", "Producto, variante y lugar del envase donde va.", (57, 4.2)),
    ]
    for n, _head, _body, (px, py) in notes:
        cx, cy = lx + px * mm * scale, ly + py * mm * scale
        c.setFillColor(BLUE)
        c.circle(cx, cy, 3.2 * mm, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont(BOLD, 9)
        c.drawCentredString(cx, cy - 1.2 * mm, n)
    colw = (W - 2 * MARGIN) / 2
    for i, (n, head, body, _pos) in enumerate(notes):
        col, row = divmod(i, 3)
        x = MARGIN + col * colw
        cy = ly - 11 * mm - row * 10 * mm
        c.setFillColor(BLUE)
        c.circle(x + 3 * mm, cy + 1 * mm, 3 * mm, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont(BOLD, 9)
        c.drawCentredString(x + 3 * mm, cy - 0.2 * mm, n)
        c.setFillColor(INK)
        c.setFont(BOLD, 9.5)
        c.drawString(x + 9 * mm, cy + 1.2 * mm, head)
        doc.paragraph(body, x + 9 * mm, cy - 3.2 * mm, colw - 12 * mm, size=8.5, color=GRAY)


def stages(doc: Doc):
    doc.new_page()
    doc.title("Para qué sirve en el día a día", "El mismo código se usa en cada etapa del producto.")
    rows = [
        (
            "Etiquetado",
            "Listo",
            "Se imprime, se pega y se escanea para dejar la etiqueta verificada. El sistema lleva la cuenta de cuántas faltan.",
        ),
        (
            "Identificar un producto",
            "Listo",
            "Escanear cualquier etiqueta muestra el producto, la variante, su SKU y su foto.",
        ),
        ("Ingreso de mercadería", "Próximo módulo", "Escanear lo que llega para sumarlo al conteo."),
        (
            "Preparación de pedidos",
            "Próximo módulo",
            "Escanear cada ítem contra el pedido; si no corresponde, avisa.",
        ),
        ("Despacho", "Próximo módulo", "Escanear todo lo que entra al bulto contra el pedido."),
    ]
    y = H - 62 * mm
    for head, status, body in rows:
        ready = status == "Listo"
        doc.c.setFillColor(WATER50)
        doc.c.setStrokeColor(WATER)
        doc.c.roundRect(MARGIN, y - 17 * mm, W - 2 * MARGIN, 20 * mm, 2.5 * mm, stroke=1, fill=1)
        doc.c.setFillColor(INK)
        doc.c.setFont(BOLD, 11.5)
        doc.c.drawString(MARGIN + 5 * mm, y - 2.5 * mm, head)
        doc.c.setFillColor(BLUE if ready else GRAY)
        doc.c.setFont(BOLD, 9)
        doc.c.drawRightString(W - MARGIN - 5 * mm, y - 2.5 * mm, status)
        doc.paragraph(body, MARGIN + 5 * mm, y - 8.5 * mm, W - 2 * MARGIN - 10 * mm, size=9.5, color=GRAY)
        y -= 25 * mm
    doc.paragraph(
        "La cámara del teléfono necesita que el sistema esté publicado con una dirección segura (HTTPS). "
        "Mientras tanto se puede escribir el código a mano o usar un lector USB.",
        MARGIN,
        y - 4 * mm,
        W - 2 * MARGIN,
        size=9.5,
        color=GRAY,
    )


def summary(doc: Doc, by_category: OrderedDict):
    doc.new_page()
    doc.title(
        "Qué se etiqueta",
        "Solo las variantes activas del catálogo. Los productos que se agreguen después reciben su código al darse de alta.",
    )
    c = doc.c
    y = H - 62 * mm
    c.setFillColor(BLUE)
    c.rect(MARGIN, y - 2 * mm, W - 2 * MARGIN, 8 * mm, stroke=0, fill=1)
    c.setFillColor(white)
    c.setFont(BOLD, 9.5)
    c.drawString(MARGIN + 4 * mm, y + 0.8 * mm, "Categoría")
    c.drawRightString(W - MARGIN - 50 * mm, y + 0.8 * mm, "Productos")
    c.drawRightString(W - MARGIN - 4 * mm, y + 0.8 * mm, "Variantes con QR")
    y -= 9 * mm
    total_p = total_v = 0
    for i, (category, items) in enumerate(by_category.items()):
        products = len({r.variant.product_id for r in items})
        total_p += products
        total_v += len(items)
        if i % 2 == 0:
            c.setFillColor(WATER50)
            c.rect(MARGIN, y - 2 * mm, W - 2 * MARGIN, 7 * mm, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont(FONT, 10)
        c.drawString(MARGIN + 4 * mm, y, category)
        c.drawRightString(W - MARGIN - 50 * mm, y, str(products))
        c.drawRightString(W - MARGIN - 4 * mm, y, str(len(items)))
        y -= 7 * mm
    c.setStrokeColor(BLUE)
    c.setLineWidth(1)
    c.line(MARGIN, y + 4 * mm, W - MARGIN, y + 4 * mm)
    c.setFont(BOLD, 10.5)
    c.setFillColor(INK)
    c.drawString(MARGIN + 4 * mm, y - 2 * mm, "Total")
    c.drawRightString(W - MARGIN - 50 * mm, y - 2 * mm, str(total_p))
    c.drawRightString(W - MARGIN - 4 * mm, y - 2 * mm, str(total_v))


def catalogue(doc: Doc, by_category: OrderedDict, placements: dict):
    cols, gap = 3, 4 * mm
    scale = (W - 2 * MARGIN - (cols - 1) * gap) / cols / pdf.BASE_W
    lw, lh = pdf.BASE_W * scale, pdf.BASE_H * scale
    bottom = 20 * mm
    for category, items in by_category.items():
        items = sorted(items, key=pdf.sort_key)
        i = 0
        first = True
        while i < len(items):
            doc.new_page()
            doc.c.setFillColor(BLUE)
            doc.c.setFont(BOLD, 13)
            doc.c.drawString(MARGIN, H - 17 * mm, category)
            doc.c.setFillColor(GRAY)
            doc.c.setFont(FONT, 9)
            doc.c.drawRightString(
                W - MARGIN, H - 17 * mm, f"{len(items)} variantes" + ("" if first else " (continúa)")
            )
            first = False
            y = H - 26 * mm - lh
            while y >= bottom and i < len(items):
                for col in range(cols):
                    if i >= len(items):
                        break
                    row = items[i]
                    doc.label(row, placements.get(category, ""), MARGIN + col * (lw + gap), y, scale=scale)
                    i += 1
                y -= lh + gap + 3 * mm


class Command(BaseCommand):
    help = "Genera el documento PDF con la marca de Deutsch que muestra las etiquetas QR (una por variante)."

    def add_arguments(self, parser):
        parser.add_argument("--salida", default="etiquetas_qr_deutsch.pdf")

    def handle(self, *args, **options):
        rows = list(VariantCode.objects.filter(variant__is_active=True).select_related("variant__product"))
        if not rows:
            raise CommandError("No hay códigos: corré primero `generar_codigos`.")
        by_category: OrderedDict = OrderedDict()
        for r in sorted(rows, key=pdf.sort_key):
            by_category.setdefault(r.variant.product.category or "Sin categoría", []).append(r)
        placements = dict(PlacementRule.objects.values_list("category", "text"))
        sample = next(
            (
                r
                for r in rows
                if {"Talle", "Color"} <= set(r.variant.attributes) and len(r.variant.product.name) < 40
            ),
            next((r for r in rows if r.variant.attributes), rows[0]),
        )
        stats = {
            "variants": len(rows),
            "products": len({r.variant.product_id for r in rows}),
            "categories": len(by_category),
        }
        doc = Doc(options["salida"], date.today())
        cover(doc, stats)
        how_it_works(doc, sample, placements.get(sample.variant.product.category, ""))
        stages(doc)
        summary(doc, by_category)
        catalogue(doc, by_category, placements)
        doc.c.showPage()
        doc.c.save()
        self.stdout.write(f"{doc.page} páginas · {stats['variants']} etiquetas en {options['salida']}")
