"""Remito interno de una transferencia entre depósitos (RC-13), A4, con reportlab."""

import io
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.core.company import format_cuit, get_company

_base = ParagraphStyle("base", fontName="Helvetica", fontSize=9, leading=11)
_h1 = ParagraphStyle("h1", parent=_base, fontName="Helvetica-Bold", fontSize=14, leading=17, spaceAfter=4)
_bold = ParagraphStyle("bold", parent=_base, fontName="Helvetica-Bold")


def _p(text, style=_base):
    return Paragraph(escape(str(text or "")), style)


def transfer_pdf(transfer) -> bytes:
    company = get_company()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm
    )
    head = company.legal_name or "Deutsch"
    if company.cuit:
        head += f" · CUIT {format_cuit(company.cuit)}"
    when = timezone.localtime(transfer.created_at).strftime("%d/%m/%Y %H:%M")
    story = [
        _p(head, _bold),
        _p(f"Remito interno de transferencia N.º {transfer.pk}", _h1),
        _p(f"Fecha: {when}"),
        _p(f"Origen: {transfer.origin.name}  →  Destino: {transfer.destination.name}"),
        _p(f"Referencia: {transfer.reference}" if transfer.reference else ""),
        _p(f"Hecha por: {transfer.created_by}" if transfer.created_by else ""),
        Spacer(1, 6 * mm),
    ]
    rows = [[_p("SKU", _bold), _p("Producto", _bold), _p("Cantidad", _bold)]]
    total = 0
    for line in transfer.lines.select_related("variant__product").order_by("id"):
        rows.append([_p(line.variant.sku), _p(line.variant.product.name), _p(f"{line.quantity:g}")])
        total += line.quantity
    rows.append([_p(""), _p("Total de unidades", _bold), _p(f"{total:g}", _bold)])
    table = Table(rows, colWidths=[40 * mm, 110 * mm, 30 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                ("ALIGN", (2, 0), (2, -1), "RIGHT"),
            ]
        )
    )
    story += [
        table,
        Spacer(1, 20 * mm),
        _p("Entregó: ____________________        Recibió: ____________________"),
    ]
    if transfer.notes:
        story.insert(-2, _p(f"Observaciones: {transfer.notes}"))
    doc.build(story)
    return buffer.getvalue()
