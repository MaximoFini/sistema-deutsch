"""Órdenes de compra (RC-09, T4): un pedido al proveedor. NO mueve stock ni cuenta corriente.

El estado se deriva, no se guarda: Cancelada si se canceló; si no, según lo recibido en compras vigentes
(Pendiente, Recibida parcial, Recibida). Recibir 6 de 10 deja la orden en «Recibida parcial» con 4 pendientes.
"""

from __future__ import annotations

import io
from decimal import Decimal
from xml.sax.saxutils import escape

from django.db import IntegrityError, transaction
from django.db.models import Max, Sum
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.audit import services as audit
from apps.core.company import format_cuit, get_company
from apps.core.safe import MAX_MONEY, MAX_QUANTITY

from . import calc
from .constants import DOC_LABELS, TAXED_RATES, is_credit_note
from .models import Purchase, PurchaseLine, PurchaseOrder, PurchaseOrderLine

ZERO = Decimal(0)
NC_CODES = [c for c in DOC_LABELS if is_credit_note(c)]
PENDING, PARTIAL, RECEIVED, CANCELLED = "pending", "partial", "received", "cancelled"
STATUS_LABELS = {
    PENDING: "Pendiente",
    PARTIAL: "Recibida parcial",
    RECEIVED: "Recibida",
    CANCELLED: "Cancelada",
}
STATUS_TONES = {PENDING: ("warning", "clock"), PARTIAL: ("info", "package-check"), RECEIVED: ("success", "check"), CANCELLED: ("neutral", "x")}  # fmt: skip


class OrderError(Exception):
    def __init__(self, errors):
        self.errors = [errors] if isinstance(errors, str) else list(errors)
        super().__init__(" ".join(self.errors))


def received_by_line(order: PurchaseOrder) -> dict[int, Decimal]:
    """Cantidad recibida por línea de la orden, en compras vigentes (las notas de crédito no cuentan)."""
    rows = (
        PurchaseLine.objects.filter(order_line__order=order, purchase__status=Purchase.Status.ACTIVE)
        .exclude(purchase__doc_type__in=NC_CODES)
        .values("order_line_id")
        .annotate(q=Sum("quantity"))
    )
    return {r["order_line_id"]: r["q"] or ZERO for r in rows}


def line_rows(order: PurchaseOrder) -> list[dict]:
    got = received_by_line(order)
    rows = []
    for line in order.lines.select_related("variant"):
        received = got.get(line.pk, ZERO)
        rows.append({"line": line, "received": received, "pending": max(ZERO, line.quantity - received)})
    return rows


def status_of(order: PurchaseOrder, rows: list[dict] | None = None) -> str:
    if order.cancelled_at:
        return CANCELLED
    rows = rows if rows is not None else line_rows(order)
    if not rows:
        return PENDING
    if all(r["pending"] == 0 for r in rows):
        return RECEIVED
    if any(r["received"] > 0 for r in rows):
        return PARTIAL
    return PENDING


def totals(order: PurchaseOrder) -> dict:
    net = vat = ZERO
    for line in order.lines.all():
        net += line.net
        vat += line.vat
    return {"net": calc.q2(net), "vat": calc.q2(vat), "total": calc.q2(net + vat)}


def _validate(supplier, fields, lines) -> list[str]:
    errors = []
    if supplier is None:
        errors.append("Elegí el proveedor.")
    elif not supplier.is_active:
        errors.append(f"El proveedor «{supplier}» está inactivo.")
    if not (fields.get("area") or "").strip():
        errors.append("Falta el área.")
    if not fields.get("date"):
        errors.append("Falta la fecha.")
    if fields.get("delivery_date") and fields.get("date") and fields["delivery_date"] < fields["date"]:
        errors.append("La fecha de entrega no puede ser anterior a la de la orden.")
    rate = fields.get("exchange_rate")
    if rate is None or Decimal(rate) <= 0:
        errors.append("El tipo de cambio tiene que ser mayor a 0.")
    if not lines:
        errors.append("Agregá al menos una línea.")
    total = ZERO
    for i, ln in enumerate(lines, start=1):
        if not (ln["description"] or ln.get("variant")):
            errors.append(f"Línea {i}: falta la descripción o el producto.")
        if ln["quantity"] <= 0:
            errors.append(f"Línea {i}: la cantidad tiene que ser mayor a 0.")
        if ln["unit_cost"] < 0:
            errors.append(f"Línea {i}: el costo no puede ser negativo.")
        if ln["quantity"] > MAX_QUANTITY:
            errors.append(f"Línea {i}: la cantidad es demasiado grande.")
        if ln["unit_cost"] > MAX_MONEY:
            errors.append(f"Línea {i}: el costo es demasiado grande.")
        if not (0 <= ln["bonus_pct"] <= 100):
            errors.append(f"Línea {i}: la bonificación va de 0 a 100 %.")
        if ln["vat_rate"] not in (ZERO, *TAXED_RATES):
            errors.append(f"Línea {i}: el IVA tiene que ser 0, 2,5, 5, 10,5, 21 o 27 %.")
        net = calc.line_net(ln["quantity"], ln["unit_cost"], ln["bonus_pct"])
        total += net + calc.line_vat(net, ln["vat_rate"])
    if lines and total <= 0:
        errors.append("El total de la orden tiene que ser mayor a 0.")
    if total > MAX_MONEY:
        errors.append("El total de la orden supera el máximo permitido.")
    if rate is not None and Decimal(rate) > Decimal("9999999999"):
        errors.append("El tipo de cambio es demasiado grande.")
    return errors


def _next_number() -> int:
    return (PurchaseOrder.objects.aggregate(m=Max("number"))["m"] or 0) + 1


def _replace_lines(order, lines) -> None:
    order.lines.all().delete()
    PurchaseOrderLine.objects.bulk_create(
        PurchaseOrderLine(
            order=order,
            variant=ln.get("variant"),
            description=(ln["description"] or str(ln.get("variant")))[:500],
            quantity=ln["quantity"],
            unit_cost=ln["unit_cost"],
            bonus_pct=ln["bonus_pct"],
            vat_rate=ln["vat_rate"],
        )  # fmt: skip
        for ln in lines
    )


def create_order(*, supplier, fields: dict, lines: list[dict], user=None, request=None) -> PurchaseOrder:
    """Crea la orden con el número correlativo siguiente (si dos personas la crean a la vez, reintenta)."""
    errors = _validate(supplier, fields, lines)
    if errors:
        raise OrderError(errors)
    for _ in range(5):
        try:
            with transaction.atomic():
                order = PurchaseOrder.objects.create(
                    supplier=supplier, number=_next_number(), area=fields["area"].strip(),
                    requester=(fields.get("requester") or "").strip(), date=fields["date"],
                    delivery_date=fields.get("delivery_date"), currency=fields["currency"],
                    exchange_rate=fields["exchange_rate"], notes=fields.get("notes", ""),
                    created_by=user if getattr(user, "pk", None) else None,
                )  # fmt: skip
                _replace_lines(order, lines)
                audit.record(
                    user, "purchasing.order_created", order, request=request,
                    after={"orden": str(order), "proveedor": str(supplier), "total": str(totals(order)["total"])},
                )  # fmt: skip
            return order
        except IntegrityError:
            continue
    raise OrderError("No pudimos asignar el número de orden. Probá de nuevo.")


@transaction.atomic
def update_order(
    order, *, supplier, fields: dict, lines: list[dict], user=None, request=None
) -> PurchaseOrder:
    order = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
    if order.cancelled_at:
        raise OrderError("La orden está cancelada: no se edita.")
    if order.purchases.filter(status=Purchase.Status.ACTIVE).exists():
        raise OrderError(
            "La orden ya tiene compras cargadas: no se edita. Cancelala y armá otra si hace falta."
        )
    errors = _validate(supplier, fields, lines)
    if errors:
        raise OrderError(errors)
    order.supplier = supplier
    order.area = fields["area"].strip()
    order.requester = (fields.get("requester") or "").strip()
    order.date = fields["date"]
    order.delivery_date = fields.get("delivery_date")
    order.currency = fields["currency"]
    order.exchange_rate = fields["exchange_rate"]
    order.notes = fields.get("notes", "")
    order.save()
    _replace_lines(order, lines)
    audit.record(
        user, "purchasing.order_updated", order, request=request, after={"total": str(totals(order)["total"])}
    )  # fmt: skip
    return order


@transaction.atomic
def cancel_order(order, *, user, request=None) -> None:
    order = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
    if order.cancelled_at:
        raise OrderError("La orden ya está cancelada.")
    if status_of(order) == RECEIVED:
        raise OrderError("La orden ya se recibió completa: no se cancela.")
    order.cancelled_at = timezone.now()
    order.cancelled_by = user if getattr(user, "pk", None) else None
    order.save(update_fields=["cancelled_at", "cancelled_by", "updated_at"])
    audit.record(user, "purchasing.order_cancelled", order, request=request)


def purchase_prefill(order: PurchaseOrder) -> dict:
    """Datos para precargar una compra desde la orden: proveedor, moneda, TC y líneas con lo que falta recibir."""
    lines = []
    for row in line_rows(order):
        if row["pending"] <= 0:
            continue
        ln = row["line"]
        lines.append(
            {
                "variant_id": ln.variant_id or "", "description": ln.description, "quantity": row["pending"],
                "unit_cost": ln.unit_cost, "bonus": ln.bonus_pct, "vat": ln.vat_rate, "order_line_id": ln.pk,
            }
        )  # fmt: skip
    return {
        "supplier": order.supplier_id,
        "currency": order.currency,
        "exchange_rate": order.exchange_rate,
        "order": order.pk,
        "lines": lines,
    }


# ── PDF y exporte ────────────────────────────────────────────────────────────

_base = ParagraphStyle("base", fontName="Helvetica", fontSize=9, leading=11)
_h1 = ParagraphStyle("h1", parent=_base, fontName="Helvetica-Bold", fontSize=14, leading=17, spaceAfter=4)
_bold = ParagraphStyle("bold", parent=_base, fontName="Helvetica-Bold")


def _p(text, style=_base):
    return Paragraph(escape(str(text or "")), style)


def _num(value) -> str:
    text = f"{Decimal(value):,.2f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def order_pdf(order: PurchaseOrder) -> bytes:
    company = get_company()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm
    )
    head = company.legal_name or "Deutsch"
    if company.cuit:
        head += f" · CUIT {format_cuit(company.cuit)}"
    supplier = order.supplier
    story = [
        _p(head, _bold),
        _p(company.fiscal_address),
        Spacer(1, 3 * mm),
        _p(f"Orden de compra N.º {order.number:06d}", _h1),
        _p(f"Fecha: {order.date:%d/%m/%Y}" + (f" · Entrega: {order.delivery_date:%d/%m/%Y}" if order.delivery_date else "")),
        _p(f"Área: {order.area}" + (f" · Solicitante: {order.requester}" if order.requester else "")),
        _p(f"Proveedor: {supplier.legal_name} · {supplier.tax_id_type} {supplier.tax_id}"),
        _p(f"Moneda: {order.currency}" + (f" · Tipo de cambio: {_num(order.exchange_rate)}" if order.currency != "ARS" else "")),
        Spacer(1, 5 * mm),
    ]  # fmt: skip
    rows = [
        [_p(h, _bold) for h in ("Cód.", "Descripción", "Cant.", "Costo s/IVA", "Bonif.", "IVA", "Subtotal")]
    ]
    for ln in order.lines.select_related("variant"):
        rows.append(
            [
                _p(ln.variant.sku if ln.variant else ""), _p(ln.description), _p(f"{ln.quantity:g}"),
                _p(_num(ln.unit_cost)), _p(f"{ln.bonus_pct:g} %" if ln.bonus_pct else ""), _p(f"{ln.vat_rate:g} %"),
                _p(_num(ln.net)),
            ]
        )  # fmt: skip
    table = Table(
        rows, colWidths=[22 * mm, 62 * mm, 16 * mm, 26 * mm, 14 * mm, 14 * mm, 26 * mm], repeatRows=1
    )
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    t = totals(order)
    story += [
        table,
        Spacer(1, 4 * mm),
        _p(f"Neto: {_num(t['net'])} · IVA: {_num(t['vat'])}"),
        _p(f"Total ({order.currency}): {_num(t['total'])}", _bold),
    ]
    if order.notes:
        story += [Spacer(1, 4 * mm), _p(f"Observaciones: {order.notes}")]
    doc.build(story)
    return buffer.getvalue()


def detail_rows(order: PurchaseOrder):
    """Filas del exporte del detalle (una por línea, con lo recibido y lo pendiente)."""
    yield ["Orden", "Proveedor", "Fecha", "Código", "Descripción", "Cantidad", "Recibido", "Pendiente",
           "Costo s/IVA", "Bonif. %", "IVA %", "Subtotal s/IVA", "Estado"]  # fmt: skip
    rows = line_rows(order)
    state = STATUS_LABELS[status_of(order, rows)]
    for r in rows:
        ln = r["line"]
        yield [
            f"{order.number:06d}", order.supplier.legal_name, order.date.isoformat(),
            ln.variant.sku if ln.variant else "", ln.description, str(ln.quantity), str(r["received"]),
            str(r["pending"]), str(ln.unit_cost), str(ln.bonus_pct), str(ln.vat_rate), str(ln.net), state,
        ]  # fmt: skip
