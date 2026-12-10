"""Stock de los pedidos: reserva al entrar, consumo al despachar, liberación al cancelar (RC-13).

Solo actúa cuando el sistema es el dueño del stock (`DataSource` de stock = sistema). Mientras Contabilium
siga siéndolo, el stock se iguala con su sincronización y estas funciones no hacen nada (regla de oro).

Cada función se puede repetir sin duplicar: lo que ya se reservó o consumió se calcula de los movimientos.
Los pedidos de Mercado Libre Full no tocan el stock del depósito (la mercadería la maneja Mercado Libre).
Los pedidos mayoristas ya se reservan al hacer el pedido (`apps/wholesale/checkout.py`): acá solo se consumen.
"""

from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Sum

from apps.catalog.models import Variant
from apps.core import sources

from . import services
from .models import StockMovement, Warehouse


def _owned() -> bool:
    return sources.is_owned_by_system("stock")


def _doc_ct():
    from apps.sales.models import SalesDocument

    return ContentType.objects.get_for_model(SalesDocument)


def _net(doc, *, affects: str, kind: str | None = None) -> dict[int, Decimal]:
    qs = StockMovement.objects.filter(reference_type=_doc_ct(), reference_id=str(doc.pk), affects=affects)
    if kind:
        qs = qs.filter(kind=kind)
    return {r["variant_id"]: r["q"] for r in qs.values("variant_id").annotate(q=Sum("quantity")) if r["q"]}


def is_full(doc) -> bool:
    return doc.shipments.filter(method="me_full").exists()


def _lines(doc) -> dict[int, Decimal]:
    totals: dict[int, Decimal] = {}
    for line in doc.lines.exclude(variant__isnull=True):
        totals[line.variant_id] = totals.get(line.variant_id, Decimal(0)) + Decimal(line.quantity)
    return totals


def _skip(doc) -> bool:
    return not _owned() or doc.is_historical or doc.doc_type != doc.DocType.ORDER or is_full(doc)


@transaction.atomic
def reserve(doc, *, user=None) -> bool:
    """Reserva lo que el pedido todavía no tiene reservado ni consumido. Devuelve True si reservó algo."""
    if _skip(doc) or doc.channel.code == "mayorista":
        return False
    already = _net(doc, affects="reserved")
    consumed = _net(doc, affects="on_hand", kind=StockMovement.Kind.SALE)
    if already or consumed:
        return False
    warehouse = services.default_warehouse()
    variants = Variant.objects.in_bulk(list(_lines(doc)))
    for variant_id, quantity in _lines(doc).items():
        services.change_reserved(
            variants[variant_id], warehouse, quantity, reference=doc, user=user,
            note=f"Reserva {doc.channel_reference or doc}",
        )  # fmt: skip
    return True


@transaction.atomic
def release(doc, *, user=None, reason="cancelado") -> bool:
    """Libera la reserva viva del pedido (cancelación)."""
    if not _owned() or doc.is_historical:
        return False
    reserved = _net(doc, affects="reserved")
    if not reserved:
        return False
    warehouse = services.default_warehouse()
    variants = Variant.objects.in_bulk(list(reserved))
    for variant_id, quantity in reserved.items():
        if quantity > 0:
            services.change_reserved(
                variants[variant_id], warehouse, -quantity, reference=doc, user=user,
                note=f"Libera reserva {doc.channel_reference or doc}: {reason}",
            )  # fmt: skip
    return True


@transaction.atomic
def consume(doc, *, user=None) -> bool:
    """Al despachar: libera la reserva y descuenta el físico (movimiento SALE). Una sola vez por pedido."""
    if _skip(doc):
        return False
    if _net(doc, affects="on_hand", kind=StockMovement.Kind.SALE):
        return False
    warehouse = services.default_warehouse()
    reserved = _net(doc, affects="reserved")
    lines = _lines(doc)
    variants = Variant.objects.in_bulk(list(set(lines) | set(reserved)))
    for variant_id, quantity in reserved.items():
        if quantity > 0:
            services.change_reserved(
                variants[variant_id], warehouse, -quantity, reference=doc, user=user,
                note=f"Despacho {doc.channel_reference or doc}",
            )  # fmt: skip
    for variant_id, quantity in lines.items():
        services.move_on_hand(
            variants[variant_id], warehouse, -quantity, kind=StockMovement.Kind.SALE, reference=doc,
            user=user, note=f"Venta {doc.channel_reference or doc}", allow_below_reserved=True,
        )  # fmt: skip
    return True


@transaction.atomic
def restock_return(return_doc, *, user=None) -> int:
    """Devolución recibida: las líneas aptas para reventa vuelven al depósito (RETURN). Las dañadas no suman."""
    if not _owned() or return_doc.is_historical:
        return 0
    if StockMovement.objects.filter(
        reference_type=_doc_ct(), reference_id=str(return_doc.pk), kind=StockMovement.Kind.RETURN
    ).exists():
        return 0
    warehouse: Warehouse = services.default_warehouse()
    count = 0
    for line in return_doc.lines.filter(condition="resellable").exclude(variant__isnull=True):
        services.move_on_hand(
            line.variant, warehouse, Decimal(line.quantity), kind=StockMovement.Kind.RETURN,
            reference=return_doc, user=user, note=f"Devolución {return_doc.channel_reference or return_doc}",
        )  # fmt: skip
        count += 1
    return count


def on_status_changed(sender, document, old, new, system=False, **kwargs):
    """Receptor de `order_status_changed`: reserva, consume o libera según el estado nuevo."""
    from apps.sales import states

    if new in (states.DISPATCHED, states.READY_FOR_PICKUP, states.DELIVERED):
        consume(document)
    elif new == states.CANCELLED:
        release(document)
    elif new in (states.NEW, states.PREPARING, states.READY):
        reserve(document)
