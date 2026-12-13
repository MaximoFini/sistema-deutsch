"""PDF de presupuestos y remitos (RC-04), con reportlab. Los datos de la empresa salen de `get_company()`.

- `quote_pdf`: presupuesto con líneas, totales (neto gravado, no gravado, IVA, total) y validez.
- `delivery_note_pdf`: remito sin precios, dos hojas: ORIGINAL y DUPLICADO.
"""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.core.company import get_company

from .models import DeliveryNote, Quote

FONT, FONT_BOLD = "Helvetica", "Helvetica-Bold"
_base = ParagraphStyle("base", fontName=FONT, fontSize=9, leading=11.5)
_small = ParagraphStyle("small", parent=_base, fontSize=7.5, leading=9, textColor=colors.HexColor("#57534e"))
_bold = ParagraphStyle("bold", parent=_base, fontName=FONT_BOLD)
_title = ParagraphStyle("title", parent=_base, fontName=FONT_BOLD, fontSize=15, leading=18)
_right = ParagraphStyle("right", parent=_base, alignment=2)
_right_bold = ParagraphStyle("rightb", parent=_right, fontName=FONT_BOLD)
_th = ParagraphStyle("th", parent=_base, fontName=FONT_BOLD, fontSize=8)
_TABLE = [
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e7e5e4")),
    ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#a8a29e")),
    ("TOPPADDING", (0, 0), (-1, -1), 3),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
]


def _p(text, style=_base) -> Paragraph:
    return Paragraph(escape(str(text if text is not None else "")).replace("\n", "<br/>"), style)


def money(value) -> str:
    """$ 1.234,56 (formato argentino)."""
    text = f"{value:,.2f}"
    return "$ " + text.replace(",", "X").replace(".", ",").replace("X", ".")


def qty(value) -> str:
    return f"{value:g}"


def _header(title: str, number: str, extra: str = "") -> Table:
    company = get_company()
    left = [
        _p(company.legal_name or company.trade_name or "Deutsch", _bold),
        _p(company.fiscal_address, _small),
        _p(
            " · ".join(
                x
                for x in (
                    f"CUIT {company.cuit}" if company.cuit else "",
                    company.get_vat_condition_display(),
                    company.phone,
                    company.email,
                )
                if x
            ),
            _small,
        ),
    ]
    right = [_p(title, _title), _p(number, _bold)]
    if extra:
        right.append(_p(extra, _small))
    table = Table([[left, right]], colWidths=[105 * mm, 75 * mm])
    table.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black)])
    )
    return table


def _customer_block(customer, address: str = "") -> Table:
    rows = [
        [_p("Cliente", _small), _p(customer.legal_name, _bold)],
        [_p("Documento", _small), _p(f"{customer.get_tax_id_type_display()} {customer.tax_id}".strip())],
        [_p("Condición IVA", _small), _p(customer.get_vat_condition_display())],
    ]
    if address:
        rows.append([_p("Domicilio de entrega", _small), _p(address)])
    table = Table(rows, colWidths=[35 * mm, 145 * mm])
    table.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    return table


def _build(story: list, title: str) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=title,
        author="Sistema Deutsch",
    )
    doc.build(story)
    return buffer.getvalue()


def quote_pdf(quote: Quote) -> bytes:
    rows = [[_p(h, _th) for h in ("Código", "Descripción", "Cant.", "Precio", "Bonif.", "IVA", "Importe")]]
    for line in quote.lines.all():
        rows.append(
            [
                _p(line.sku),
                _p(line.description),
                _p(qty(line.quantity), _right),
                _p(money(line.unit_price), _right),
                _p(f"{line.discount_pct:g} %" if line.discount_pct else "", _right),
                _p(f"{line.vat_rate:g} %", _right),
                _p(money(line.line_net), _right),
            ]
        )
    table = Table(
        rows, colWidths=[22 * mm, 66 * mm, 15 * mm, 25 * mm, 14 * mm, 14 * mm, 24 * mm], repeatRows=1
    )
    table.setStyle(TableStyle(_TABLE))
    totals = [
        [_p("Neto gravado", _right), _p(money(quote.taxed_net), _right)],
        [_p("No gravado / exento", _right), _p(money(quote.untaxed_net), _right)],
        [_p("IVA", _right), _p(money(quote.vat_total), _right)],
        [_p("Total", _right_bold), _p(money(quote.total), _right_bold)],
    ]
    totals_table = Table(totals, colWidths=[40 * mm, 30 * mm], hAlign="RIGHT")
    totals_table.setStyle(TableStyle([("LINEABOVE", (0, 3), (-1, 3), 0.8, colors.black)]))
    story = [
        _header("PRESUPUESTO", f"N.º {quote.number:08d}", f"Fecha {quote.issued_on:%d/%m/%Y}"),
        Spacer(1, 4 * mm),
        _customer_block(quote.customer),
        Spacer(1, 3 * mm),
    ]
    if quote.title:
        story += [_p(quote.title, _bold), Spacer(1, 2 * mm)]
    story += [table, Spacer(1, 3 * mm), totals_table, Spacer(1, 5 * mm)]
    story.append(_p(f"Válido hasta el {quote.valid_until:%d/%m/%Y}.", _bold))
    if quote.payment_terms:
        story.append(_p(f"Condición de pago: {quote.payment_terms}"))
    if quote.notes:
        story += [Spacer(1, 2 * mm), _p(quote.notes)]
    story += [Spacer(1, 6 * mm), _p("Documento no válido como factura.", _small)]
    return _build(story, f"Presupuesto {quote.number:08d}")


def delivery_note_pdf(note: DeliveryNote) -> bytes:
    """Remito sin precios. Dos hojas iguales: ORIGINAL y DUPLICADO."""
    story: list = []
    for copy in ("ORIGINAL", "DUPLICADO"):
        rows = [[_p(h, _th) for h in ("Código", "Descripción", "Cantidad")]]
        for line in note.lines.all():
            rows.append([_p(line.sku), _p(line.description), _p(qty(line.quantity), _right)])
        table = Table(rows, colWidths=[30 * mm, 120 * mm, 30 * mm], repeatRows=1)
        table.setStyle(TableStyle(_TABLE))
        story += [
            _header("REMITO X", note.full_number, f"{copy} · Fecha {note.issued_on:%d/%m/%Y}"),
            Spacer(1, 4 * mm),
            _customer_block(note.customer, note.address),
            Spacer(1, 3 * mm),
        ]
        extras = []
        if note.sales_condition:
            extras.append(f"Condición de venta: {note.sales_condition}")
        if note.transport:
            extras.append(f"Transporte: {note.transport}")
        extras.append(f"Bultos: {note.packages}")
        story += [_p(" · ".join(extras)), Spacer(1, 3 * mm), table]
        if note.notes:
            story += [Spacer(1, 3 * mm), _p(note.notes)]
        if note.voided_at:
            story += [Spacer(1, 3 * mm), _p("REMITO ANULADO", _bold)]
        story += [
            Spacer(1, 18 * mm),
            _p("Firma y aclaración de quien recibe: ______________________________"),
            Spacer(1, 4 * mm),
            _p("Documento no válido como factura.", _small),
        ]
        if copy == "ORIGINAL":
            story.append(PageBreak())
    return _build(story, f"Remito {note.full_number}")
