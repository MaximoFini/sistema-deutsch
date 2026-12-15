"""Remitos (RC-04, DDEV-102).

Remito interno «X»: no es un comprobante de ARCA (si el contador dice que hace falta uno electrónico,
llega con RC-05). Tiene numeración propia por punto de venta, nunca muestra precios y no mueve stock.
Se genera desde un pedido (las líneas pendientes de entregar) o desde un presupuesto.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.db import DataError, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.audit import services as audit
from apps.catalog.models import Variant
from apps.customers.models import Customer

from . import states
from .models import DeliveryNote, DeliveryNoteLine, Quote, SalesDocument, SalesLine
from .numbering import next_counter
from .templatetags.orders import address_text

DEFAULT_POINT_OF_SALE = 1
MAX_POINT_OF_SALE = 32767  # el campo de la base es un entero corto
MAX_PACKAGES = 50
MAX_QUANTITY = Decimal("999999")


class DeliveryNoteError(Exception):
    """Algo no se puede hacer con el remito; el mensaje se muestra tal cual."""


@dataclass
class NoteLineInput:
    quantity: Decimal
    description: str = ""
    variant: Variant | None = None
    order_line: SalesLine | None = None


def counter_key(point_of_sale: int) -> str:
    return f"remito-{point_of_sale}"


def delivered_quantity(order_line: SalesLine) -> Decimal:
    """Lo que ya salió en remitos vigentes (los anulados no cuentan)."""
    total = DeliveryNoteLine.objects.filter(order_line=order_line, note__voided_at__isnull=True).aggregate(
        t=Sum("quantity")
    )["t"]
    return Decimal(total or 0)


def pending_lines(order: SalesDocument) -> list[tuple[SalesLine, Decimal]]:
    """Líneas del pedido con lo que falta entregar (> 0)."""
    rows = []
    for line in order.lines.select_related("variant__product"):
        pending = Decimal(line.quantity) - delivered_quantity(line)
        if pending > 0:
            rows.append((line, pending))
    return rows


def suggested_address(customer: Customer | None, order: SalesDocument | None = None) -> str:
    """Domicilio de entrega sugerido: el del envío del pedido; si no, el de envío o fiscal del cliente."""
    if order is not None:
        shipment = order.shipments.exclude(address__isnull=True).first()
        if shipment is not None:
            text = address_text(shipment.address)
            if text:
                return text[:300]
    if customer is not None:
        address = customer.addresses.filter(kind="shipping").first() or customer.addresses.first()
        if address is not None:
            parts = [
                f"{address.street} {address.number}".strip(),
                address.floor,
                address.city,
                address.province,
            ]
            return ", ".join(p for p in parts if p)[:300]
    return ""


def clean_packages(value) -> int:
    """Bultos del remito: un entero de 1 a 50."""
    try:
        packages = 1 if value in (None, "") else int(value)
    except (TypeError, ValueError):
        raise DeliveryNoteError("Los bultos tienen que ser un número entero.") from None
    if not 1 <= packages <= MAX_PACKAGES:
        raise DeliveryNoteError(f"Los bultos tienen que ser entre 1 y {MAX_PACKAGES}.")
    return packages


def _validate(address: str, lines: list[NoteLineInput]) -> None:
    if not address.strip():
        raise DeliveryNoteError("Falta el domicilio de entrega.")
    if not lines:
        raise DeliveryNoteError("El remito necesita al menos una línea.")
    for i, line in enumerate(lines, start=1):
        if Decimal(line.quantity) <= 0:
            raise DeliveryNoteError(f"Línea {i}: la cantidad tiene que ser mayor a 0.")
        if Decimal(line.quantity) > MAX_QUANTITY:
            raise DeliveryNoteError(f"Línea {i}: la cantidad no puede superar {MAX_QUANTITY:,.0f}.")
        if not (line.description or line.variant or line.order_line):
            raise DeliveryNoteError(f"Línea {i}: falta la descripción.")


def create_delivery_note(**kwargs) -> DeliveryNote:
    """Emite el remito. Un número que no entra en la base se informa como error claro (no un 500)."""
    try:
        return _create_delivery_note(**kwargs)
    except (ArithmeticError, DataError):
        raise DeliveryNoteError("Algún número del remito es demasiado grande. Revisalo.") from None


@transaction.atomic
def _create_delivery_note(
    *,
    customer: Customer,
    address: str,
    lines: list[NoteLineInput],
    user,
    point_of_sale: int = DEFAULT_POINT_OF_SALE,
    issued_on: date | None = None,
    sales_condition: str = "",
    transport: str = "",
    packages: int = 1,
    notes: str = "",
    order: SalesDocument | None = None,
    quote: Quote | None = None,
    request=None,
) -> DeliveryNote:
    if not user.has_perm("sales.add_deliverynote"):
        raise PermissionDenied
    if customer is None:
        raise DeliveryNoteError("Falta el cliente.")
    if not 1 <= point_of_sale <= MAX_POINT_OF_SALE:
        raise DeliveryNoteError(f"El punto de venta tiene que ser un número entre 1 y {MAX_POINT_OF_SALE}.")
    packages = clean_packages(packages)
    if order is not None and (order.is_historical or order.status == states.CANCELLED):
        raise DeliveryNoteError(
            "No se emiten remitos de un pedido cancelado ni de un pedido histórico importado."
        )
    _validate(address, lines)
    # Un pedido no se puede remitir de más: se compara contra lo pendiente, con las filas bloqueadas.
    asked: dict[int, Decimal] = {}
    for line in lines:
        if line.order_line is not None:
            asked[line.order_line.pk] = asked.get(line.order_line.pk, Decimal(0)) + Decimal(line.quantity)
    if asked:
        locked = {ol.pk: ol for ol in SalesLine.objects.select_for_update(of=("self",)).filter(pk__in=asked)}
        for pk, qty in asked.items():
            pending = Decimal(locked[pk].quantity) - delivered_quantity(locked[pk])
            if qty > pending:
                raise DeliveryNoteError(
                    f"«{locked[pk].description_snapshot}»: pediste remitar {qty:g} y solo quedan {pending:g} por entregar."
                )
    note = DeliveryNote.objects.create(
        point_of_sale=point_of_sale,
        number=next_counter(counter_key(point_of_sale)),
        customer=customer,
        issued_on=issued_on or timezone.localdate(),
        address=address.strip()[:300],
        sales_condition=sales_condition.strip(),
        transport=transport.strip(),
        packages=packages,
        notes=notes.strip(),
        order=order,
        quote=quote,
        created_by=user,
    )
    for line in lines:
        ol = line.order_line
        variant = line.variant or (ol.variant if ol else None)
        DeliveryNoteLine.objects.create(
            note=note,
            order_line=ol,
            variant=variant,
            sku=(variant.sku if variant else (ol.sku_snapshot if ol else "")),
            description=(line.description or (ol.description_snapshot if ol else ""))[:300],
            quantity=Decimal(line.quantity),
        )
    audit.record(
        user,
        "delivery_note.created",
        note,
        request=request,
        after={"número": note.full_number, "cliente": str(customer)},
    )
    return note


def lines_from_order(order: SalesDocument) -> list[NoteLineInput]:
    return [
        NoteLineInput(
            quantity=pending, description=line.description_snapshot, order_line=line, variant=line.variant
        )
        for line, pending in pending_lines(order)
    ]


def lines_from_quote(quote: Quote) -> list[NoteLineInput]:
    return [
        NoteLineInput(quantity=line.quantity, description=line.description, variant=line.variant)
        for line in quote.lines.select_related("variant")
    ]


@transaction.atomic
def update_header(
    note: DeliveryNote,
    *,
    user,
    address: str,
    sales_condition: str = "",
    transport: str = "",
    packages: int = 1,
    notes: str = "",
    request=None,
) -> DeliveryNote:
    """Se edita el encabezado; las líneas no (para cambiarlas se anula y se emite otro)."""
    if not user.has_perm("sales.change_deliverynote"):
        raise PermissionDenied
    if note.voided_at:
        raise DeliveryNoteError("El remito está anulado y no se puede editar.")
    if not address.strip():
        raise DeliveryNoteError("Falta el domicilio de entrega.")
    note.address = address.strip()[:300]
    note.sales_condition, note.transport = sales_condition.strip(), transport.strip()
    note.packages, note.notes = clean_packages(packages), notes.strip()
    note.save()
    audit.record(user, "delivery_note.updated", note, request=request)
    return note


@transaction.atomic
def void(note: DeliveryNote, *, user, request=None) -> DeliveryNote:
    """Anula el remito: conserva el número (no se reutiliza) y libera lo remitido del pedido."""
    if not user.has_perm("sales.void_deliverynote"):
        raise PermissionDenied
    if note.voided_at:
        raise DeliveryNoteError("El remito ya está anulado.")
    note.voided_at = timezone.now()
    note.save(update_fields=["voided_at", "updated_at"])
    audit.record(user, "delivery_note.voided", note, request=request)
    return note
