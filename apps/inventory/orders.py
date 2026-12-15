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


def _net_by_warehouse(doc, *, affects: str) -> dict[tuple[int, int], Decimal]:
    """Neto por (variante, depósito): la reserva se libera donde se hizo, aunque el depósito por defecto cambie."""
    qs = StockMovement.objects.filter(reference_type=_doc_ct(), reference_id=str(doc.pk), affects=affects)
    return {
        (r["variant_id"], r["warehouse_id"]): r["q"]
        for r in qs.values("variant_id", "warehouse_id").annotate(q=Sum("quantity"))
        if r["q"]
    }


def _warehouse_of_reservation(reserved: dict[tuple[int, int], Decimal], variant_id: int, fallback):
    """Depósito donde el pedido tiene reservada esa variante (el de mayor reserva); si no, el que se pasa."""
    options = [(q, wh) for (vid, wh), q in reserved.items() if vid == variant_id and q > 0]
    if not options:
        return fallback
    return Warehouse.objects.get(pk=max(options, key=lambda o: o[0])[1])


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
    reserved = _net_by_warehouse(doc, affects="reserved")
    if not reserved:
        return False
    variants = Variant.objects.in_bulk([vid for vid, _ in reserved])
    warehouses = Warehouse.objects.in_bulk([wid for _, wid in reserved])
    for (variant_id, warehouse_id), quantity in sorted(reserved.items()):
        if quantity > 0:
            services.change_reserved(
                variants[variant_id], warehouses[warehouse_id], -quantity, reference=doc, user=user,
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
    default = services.default_warehouse()
    reserved = _net_by_warehouse(doc, affects="reserved")
    lines = _lines(doc)
    variants = Variant.objects.in_bulk(list(set(lines) | {vid for vid, _ in reserved}))
    warehouses = Warehouse.objects.in_bulk([wid for _, wid in reserved])
    for (variant_id, warehouse_id), quantity in sorted(reserved.items()):
        if quantity > 0:  # se libera en el depósito donde se reservó
            services.change_reserved(
                variants[variant_id], warehouses[warehouse_id], -quantity, reference=doc, user=user,
                note=f"Despacho {doc.channel_reference or doc}",
            )  # fmt: skip
    for variant_id, quantity in lines.items():
        services.move_on_hand(
            variants[variant_id], _warehouse_of_reservation(reserved, variant_id, default), -quantity,
            kind=StockMovement.Kind.SALE, reference=doc,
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


def alert_cancelled_after_dispatch(doc, old=None) -> bool:
    """Cancelado en el canal cuando la mercadería ya había salido: el stock NO se repone solo (no se inventa
    stock); se avisa a administración para que revise si la mercadería volvió y la reponga a mano."""
    from apps.alerts import services as alerts
    from apps.sales import states

    if doc.is_historical or doc.doc_type != doc.DocType.ORDER:
        return False
    sold = _net(doc, affects="on_hand", kind=StockMovement.Kind.SALE)
    if not sold and old not in (states.DISPATCHED, states.READY_FOR_PICKUP):
        return False
    ref = doc.channel_reference or str(doc)
    alerts.emit(
        "orders.cancelled_in_progress",
        title=f"Se canceló {ref}, que ya había salido del depósito",
        body="El stock no se repuso solo. Revisar si la mercadería vuelve y, en ese caso, ajustar el stock a mano.",
        link_url=f"/pedidos/{doc.pk}/",
        dedupe_key=f"cancel-dispatched:{doc.pk}",
    )
    return True


def on_status_changed(sender, document, old, new, system=False, **kwargs):
    """Receptor de `order_status_changed`: reserva, consume o libera según el estado nuevo."""
    from apps.sales import states

    if new in (states.DISPATCHED, states.READY_FOR_PICKUP, states.DELIVERED):
        consume(document)
    elif new == states.CANCELLED:
        if not release(document):
            alert_cancelled_after_dispatch(document, old)
    elif new in (states.NEW, states.PREPARING, states.READY):
        reserve(document)
