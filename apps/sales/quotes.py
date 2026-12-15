"""Presupuestos (RC-04, DDEV-102).

Un presupuesto no reserva ni mueve stock. Recién al convertirlo nace un pedido manual con las mismas
líneas (con IVA incluido en el precio, como los demás pedidos manuales). Los totales siguen la regla de
Contabilium (02 §5.3): por línea `neto = cantidad × precio sin IVA × (1 − bonificación)` y
`IVA = neto × alícuota`, los dos redondeados al centavo.
"""

from __future__ import annotations

import functools
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import PermissionDenied
from django.db import DataError, transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.catalog.models import Variant
from apps.customers.models import Customer
from apps.integrations.models import Channel

from . import states
from .manual import DELIVERY_METHODS
from .models import Payment, Quote, QuoteLine, SalesDocument, SalesLine, Shipment
from .numbering import next_counter

CENT = Decimal("0.01")
VAT_RATES = (Decimal("0"), Decimal("2.5"), Decimal("5"), Decimal("10.5"), Decimal("21"), Decimal("27"))
VALIDITY_DAYS = 30
COUNTER_KEY = "quote"
MIN_QUANTITY = Decimal("0.001")
MAX_QUANTITY = Decimal("999999")
MAX_UNIT_PRICE = Decimal("9999999999")
MAX_AMOUNT = Decimal("999999999999")  # 10**12 - 1: lo que entra en un DecimalField(14, 2)

TRANSITIONS = {
    Quote.Status.DRAFT: (Quote.Status.SENT, Quote.Status.APPROVED),
    Quote.Status.SENT: (Quote.Status.APPROVED, Quote.Status.REJECTED),
}


class QuoteError(Exception):
    """Algo no se puede hacer con el presupuesto; el mensaje se muestra tal cual."""


def _numbers_guard(func):
    """Un número que no entra en la base se informa como error claro (no un 500)."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except (ArithmeticError, DataError):
            raise QuoteError("Alguna cantidad o precio es demasiado grande. Revisá los números.") from None

    return wrapper


@dataclass
class QuoteLineInput:
    quantity: Decimal
    unit_price: Decimal  # sin IVA
    description: str = ""
    variant: Variant | None = None
    discount_pct: Decimal = Decimal(0)
    vat_rate: Decimal = Decimal(21)


def line_amounts(quantity, unit_price, discount_pct, vat_rate) -> tuple[Decimal, Decimal]:
    """(neto, IVA) de una línea, redondeados a 2 decimales."""
    net = (Decimal(quantity) * Decimal(unit_price) * (1 - Decimal(discount_pct or 0) / 100)).quantize(
        CENT, ROUND_HALF_UP
    )
    vat = (net * Decimal(vat_rate or 0) / 100).quantize(CENT, ROUND_HALF_UP)
    return net, vat


def default_valid_until(issued_on: date | None = None) -> date:
    return (issued_on or timezone.localdate()) + timedelta(days=VALIDITY_DAYS)


def suggested_net_price(variant: Variant, customer: Customer | None = None, vat_rate=Decimal(21)):
    """Precio de lista sin IVA (con el descuento fijo del cliente), o None si la variante no tiene precio."""
    from .manual import apply_fixed_discount, reference_price

    gross = reference_price(variant)
    if gross is None:
        return None
    if customer is not None:
        gross = apply_fixed_discount(gross, customer)
    return (Decimal(gross) / (1 + Decimal(vat_rate) / 100)).quantize(CENT, ROUND_HALF_UP)


def variant_description(variant: Variant) -> str:
    attrs = " / ".join(str(v) for v in variant.attributes.values())
    name = f"{variant.product.name} ({attrs})" if attrs else variant.product.name
    return name[:300]


def _validate(customer, lines, issued_on, valid_until) -> None:
    if customer is None:
        raise QuoteError("Elegí un cliente.")
    if not lines:
        raise QuoteError("Agregá al menos una línea.")
    if valid_until < issued_on:
        raise QuoteError("La fecha de validez no puede ser anterior a la del presupuesto.")
    total = Decimal(0)
    for i, line in enumerate(lines, start=1):
        if not (line.description or line.variant):
            raise QuoteError(f"Línea {i}: falta la descripción.")
        quantity, unit_price = Decimal(line.quantity), Decimal(line.unit_price)
        if not quantity.is_finite() or quantity < MIN_QUANTITY:
            raise QuoteError(f"Línea {i}: la cantidad tiene que ser 0,001 o más.")
        if quantity > MAX_QUANTITY:
            raise QuoteError(f"Línea {i}: la cantidad no puede superar {MAX_QUANTITY:,.0f}.")
        if not unit_price.is_finite() or unit_price <= 0:
            raise QuoteError(f"Línea {i}: el precio tiene que ser mayor a 0.")
        if unit_price > MAX_UNIT_PRICE:
            raise QuoteError(f"Línea {i}: el precio es demasiado grande (máximo {MAX_UNIT_PRICE:,.0f}).")
        if not (0 <= Decimal(line.discount_pct) <= 100):
            raise QuoteError(f"Línea {i}: la bonificación tiene que estar entre 0 y 100.")
        if Decimal(line.vat_rate) not in VAT_RATES:
            raise QuoteError(f"Línea {i}: la alícuota de IVA no es válida.")
        net, vat = line_amounts(line.quantity, line.unit_price, line.discount_pct, line.vat_rate)
        if net + vat > MAX_AMOUNT:
            raise QuoteError(f"Línea {i}: el total de la línea es demasiado grande. Revisá cantidad y precio.")
        total += net + vat
        if total > MAX_AMOUNT:
            raise QuoteError("El total del presupuesto es demasiado grande. Revisá cantidades y precios.")
    if total <= 0:
        raise QuoteError("El total del presupuesto debe ser mayor a 0.")


def _replace_lines(quote: Quote, lines: list[QuoteLineInput]) -> None:
    quote.lines.all().delete()
    for line in lines:
        QuoteLine.objects.create(
            quote=quote,
            variant=line.variant,
            sku=line.variant.sku if line.variant else "",
            description=(line.description or variant_description(line.variant))[:300],
            quantity=Decimal(line.quantity),
            unit_price=Decimal(line.unit_price),
            discount_pct=Decimal(line.discount_pct),
            vat_rate=Decimal(line.vat_rate),
        )
    recalculate(quote)


def recalculate(quote: Quote) -> None:
    taxed = untaxed = vat = Decimal(0)
    for line in quote.lines.all():
        if Decimal(line.vat_rate) > 0:
            taxed += line.line_net
        else:
            untaxed += line.line_net
        vat += line.line_vat
    quote.taxed_net, quote.untaxed_net, quote.vat_total = taxed, untaxed, vat
    quote.total = taxed + untaxed + vat
    quote.save(update_fields=["taxed_net", "untaxed_net", "vat_total", "total", "updated_at"])


def is_editable(quote: Quote) -> bool:
    return quote.status == Quote.Status.DRAFT


@_numbers_guard
@transaction.atomic
def create_quote(
    *,
    customer: Customer | None,
    lines: list[QuoteLineInput],
    user,
    issued_on: date | None = None,
    valid_until: date | None = None,
    payment_terms: str = "",
    seller=None,
    notes: str = "",
    title: str = "",
    request=None,
) -> Quote:
    if not user.has_perm("sales.add_quote"):
        raise PermissionDenied
    issued_on = issued_on or timezone.localdate()
    valid_until = valid_until or default_valid_until(issued_on)
    _validate(customer, lines, issued_on, valid_until)
    quote = Quote.objects.create(
        number=next_counter(COUNTER_KEY),
        customer=customer,
        title=title.strip(),
        issued_on=issued_on,
        valid_until=valid_until,
        payment_terms=payment_terms.strip(),
        seller=seller or (customer.seller if customer.seller_id else None),
        notes=notes.strip(),
        created_by=user,
    )
    _replace_lines(quote, lines)
    audit.record(
        user,
        "quote.created",
        quote,
        request=request,
        after={"cliente": str(customer), "total": str(quote.total)},
    )
    return quote


@_numbers_guard
@transaction.atomic
def update_quote(
    quote: Quote,
    *,
    customer: Customer | None,
    lines: list[QuoteLineInput],
    user,
    issued_on: date,
    valid_until: date,
    payment_terms: str = "",
    seller=None,
    notes: str = "",
    title: str = "",
    request=None,
) -> Quote:
    if not user.has_perm("sales.change_quote"):
        raise PermissionDenied
    quote = Quote.objects.select_for_update().get(pk=quote.pk)
    if not is_editable(quote):
        raise QuoteError("Solo se puede editar un presupuesto en borrador. Duplicalo para armar uno nuevo.")
    _validate(customer, lines, issued_on, valid_until)
    before = {"total": str(quote.total)}
    quote.customer = customer
    quote.issued_on, quote.valid_until = issued_on, valid_until
    quote.payment_terms, quote.notes, quote.title = payment_terms.strip(), notes.strip(), title.strip()
    quote.seller = seller
    quote.save()
    _replace_lines(quote, lines)
    audit.record(
        user, "quote.updated", quote, request=request, before=before, after={"total": str(quote.total)}
    )
    return quote


def _require_open(quote: Quote) -> None:
    if quote.is_expired():
        raise QuoteError("El presupuesto está vencido. Duplicalo con una validez nueva.")


@transaction.atomic
def set_status(quote: Quote, to: str, *, user, request=None) -> Quote:
    """Transición explícita (Contabilium deja pasar de cualquier estado a cualquiera; acá no)."""
    quote = Quote.objects.select_for_update().get(pk=quote.pk)
    if to in (Quote.Status.APPROVED, Quote.Status.REJECTED) and not user.has_perm("sales.approve_quote"):
        raise PermissionDenied
    if to == Quote.Status.SENT and not user.has_perm("sales.change_quote"):
        raise PermissionDenied
    if to not in TRANSITIONS.get(quote.status, ()):
        raise QuoteError(
            f"Un presupuesto «{quote.get_status_display().lower()}» no puede pasar a «{Quote.Status(to).label.lower()}»."
        )
    if to != Quote.Status.REJECTED:
        _require_open(quote)
    before = quote.status
    quote.status = to
    if to == Quote.Status.SENT:
        quote.sent_at = timezone.now()
    quote.save(update_fields=["status", "sent_at", "updated_at"])
    audit.record(
        user, "quote.status_changed", quote, request=request, before={"estado": before}, after={"estado": to}
    )
    return quote


@transaction.atomic
def duplicate(quote: Quote, *, user, request=None) -> Quote:
    if not user.has_perm("sales.add_quote"):
        raise PermissionDenied
    lines = [
        QuoteLineInput(
            quantity=line.quantity,
            unit_price=line.unit_price,
            description=line.description,
            variant=line.variant,
            discount_pct=line.discount_pct,
            vat_rate=line.vat_rate,
        )
        for line in quote.lines.select_related("variant__product")
    ]
    return create_quote(
        customer=quote.customer,
        lines=lines,
        user=user,
        payment_terms=quote.payment_terms,
        seller=quote.seller,
        notes=quote.notes,
        title=quote.title,
        request=request,
    )


@_numbers_guard
@transaction.atomic
def convert_to_order(
    quote: Quote, *, user, delivery: str = Shipment.Method.PICKUP, request=None
) -> SalesDocument:
    """Crea un pedido manual con las mismas líneas. Se puede hacer una sola vez."""
    if not (user.has_perm("sales.approve_quote") and user.has_perm("sales.add_manual_order")):
        raise PermissionDenied
    quote = Quote.objects.select_for_update().get(pk=quote.pk)
    if quote.converted_order_id or quote.status == Quote.Status.CONVERTED:
        raise QuoteError("Este presupuesto ya se convirtió en pedido.")
    if quote.status != Quote.Status.APPROVED:
        raise QuoteError("Solo se puede convertir un presupuesto aprobado.")
    _require_open(quote)
    if quote.customer.kind == Customer.Kind.WHOLESALE:
        raise QuoteError(
            "Los pedidos de clientes mayoristas se cargan desde la tienda mayorista (vendedor en nombre del cliente)."
        )
    if delivery not in DELIVERY_METHODS:
        raise QuoteError("Elegí la forma de entrega.")
    now = timezone.now()
    doc = SalesDocument.objects.create(
        doc_type=SalesDocument.DocType.ORDER,
        channel=Channel.objects.get(code="manual"),
        customer=quote.customer,
        seller=quote.seller,
        status=states.NEW,
        status_changed_at=now,
        issued_at=now,
        ready_at=now,
        notes=f"Presupuesto {quote.number:08d}. {quote.notes}".strip(),
    )
    doc.channel_reference = f"Manual #{doc.number}"
    for line in quote.lines.select_related("variant"):
        gross_total = line.line_net + line.line_vat
        unit_gross = (gross_total / Decimal(line.quantity)).quantize(CENT, ROUND_HALF_UP)
        SalesLine.objects.create(
            document=doc,
            variant=line.variant,
            sku_snapshot=line.sku,
            description_snapshot=line.description,
            quantity=line.quantity,
            unit_price=unit_gross,
            # Lo que haga falta para que el total de la línea sea exactamente el del presupuesto.
            discount=(Decimal(line.quantity) * unit_gross - gross_total).quantize(CENT),
            vat_rate=line.vat_rate,
        )
    doc.recalculate_totals(save=False)
    doc.save()
    Payment.objects.create(
        document=doc,
        method=Payment.Method.CASH,
        amount=doc.total,
        status=Payment.Status.PENDING,
        external_reference="presupuesto",
    )
    Shipment.objects.create(document=doc, method=delivery, status="pending")
    quote.status = Quote.Status.CONVERTED
    quote.converted_order = doc
    quote.save(update_fields=["status", "converted_order", "updated_at"])
    audit.record(
        user,
        "quote.converted",
        quote,
        request=request,
        after={"pedido": doc.channel_reference, "total": str(doc.total)},
    )
    states.emit_new_order(doc)
    return doc


def send_by_email(quote: Quote, *, user, request=None):
    """Encola el email con el PDF adjunto y deja el presupuesto en «Enviado» si estaba en borrador."""
    if not user.has_perm("sales.change_quote"):
        raise PermissionDenied
    if not quote.customer.email:
        raise QuoteError("El cliente no tiene email cargado. Completalo en su ficha.")
    if quote.status in (Quote.Status.REJECTED, Quote.Status.CONVERTED):
        raise QuoteError(
            f"Un presupuesto «{quote.get_status_display().lower()}» no se envía por email. "
            "Duplicalo si hace falta mandar uno nuevo."
        )
    _require_open(quote)
    from apps.wholesale import mail

    from .pdf import quote_pdf

    with transaction.atomic():
        email = mail.enqueue(
            "quote_sent",
            quote.customer.email,
            {
                "cliente": quote.customer.legal_name,
                "presupuesto": f"{quote.number:08d}",
                "total": f"${quote.total:,.2f}",
                "vence": quote.valid_until.strftime("%d/%m/%Y"),
            },
            attachment=(f"presupuesto-{quote.number:08d}.pdf", quote_pdf(quote)),
        )
        if email is None:
            raise QuoteError("No se pudo preparar el email: falta la plantilla «Presupuesto enviado».")
        if quote.status == Quote.Status.DRAFT:
            set_status(quote, Quote.Status.SENT, user=user, request=request)
        else:
            Quote.objects.filter(pk=quote.pk).update(sent_at=timezone.now())
        audit.record(user, "quote.emailed", quote, request=request, after={"para": quote.customer.email})
    return email
