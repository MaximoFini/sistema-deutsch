"""Único punto de escritura de stock (principio ERP n.º 3): todo cambio deja un movimiento.

Todo movimiento que cambia `on_hand` guarda `on_hand_after` (el saldo físico que quedó), que usan los
reportes de M7. Los de reserva no cambian el físico y lo dejan vacío.
"""

from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.db import transaction

from .models import StockLevel, StockMovement, Warehouse


def is_service(variant) -> bool:
    """Un servicio se vende sin stock y no genera movimientos (RC-03)."""
    from apps.catalog.models import Product

    return variant.product.kind == Product.Kind.SERVICE


def default_warehouse() -> Warehouse:
    return Warehouse.objects.get(is_default=True)


def assert_can_use_warehouse(user, warehouse) -> None:
    """RC-01: un usuario con depósitos permitidos no puede operar en otros (403). Sin restricción = todos."""
    if user is None or not getattr(user, "is_authenticated", False):
        return
    allowed = list(user.restricted_warehouses.values_list("pk", flat=True))
    if allowed and warehouse.pk not in allowed:
        raise PermissionDenied(f"No tenés permiso para operar en el depósito {warehouse.name}.")


@transaction.atomic
def apply_sync_level(variant, warehouse, quantity, source=StockMovement.Source.CONTABILIUM_SYNC, note=""):
    """Iguala el stock físico al valor informado por la fuente de verdad (hoy Contabilium).

    Registra un movimiento `sync_adjustment` por la diferencia. Si no hay diferencia, no hace nada.
    Devuelve el movimiento creado o None.
    """
    quantity = Decimal(quantity)
    level, _ = StockLevel.objects.select_for_update().get_or_create(variant=variant, warehouse=warehouse)
    delta = quantity - level.on_hand
    if delta == 0:
        return None
    movement = StockMovement.objects.create(
        variant=variant,
        warehouse=warehouse,
        kind=StockMovement.Kind.SYNC_ADJUSTMENT,
        quantity=delta,
        source=source,
        note=note,
        on_hand_after=quantity,  # M7: saldo físico después del movimiento ("se agota seguido")
    )
    level.on_hand = quantity
    level.save(update_fields=["on_hand", "updated_at"])
    return movement


@transaction.atomic
def change_reserved(variant, warehouse, delta, reference=None, user=None, note=""):
    """Reserva (delta > 0) o libera (delta < 0) stock, p. ej. pedidos mayoristas sin pagar (M8)."""
    if is_service(variant):
        return None
    delta = Decimal(delta)
    level, _ = StockLevel.objects.select_for_update().get_or_create(variant=variant, warehouse=warehouse)
    movement = StockMovement(
        variant=variant,
        warehouse=warehouse,
        kind=StockMovement.Kind.RESERVATION if delta > 0 else StockMovement.Kind.RELEASE,
        quantity=delta,
        affects="reserved",
        source=StockMovement.Source.SYSTEM,
        created_by=user,
        note=note,
    )
    if reference is not None:
        movement.reference = reference
    movement.save()
    level.reserved = max(Decimal(0), level.reserved + delta)
    level.save(update_fields=["reserved", "updated_at"])
    return movement


@transaction.atomic
def move_on_hand(
    variant, warehouse, delta, *, kind, reference=None, user=None, note="", allow_below_reserved=False
):
    """Suma (delta > 0) o resta (delta < 0) stock físico y deja el movimiento (RC-13).

    No deja el físico por debajo de lo reservado del depósito (igual que Contabilium), salvo que se pida.
    """
    if is_service(variant):
        return None
    delta = Decimal(delta)
    level, _ = StockLevel.objects.select_for_update().get_or_create(variant=variant, warehouse=warehouse)
    new_on_hand = level.on_hand + delta
    if not allow_below_reserved and delta < 0 and new_on_hand < level.reserved:
        raise StockError(
            f"{variant.sku}: en {warehouse.name} hay {level.on_hand:g} y {level.reserved:g} reservadas. "
            f"Quedarían {new_on_hand:g}, menos de lo reservado."
        )
    movement = StockMovement(
        variant=variant,
        warehouse=warehouse,
        kind=kind,
        quantity=delta,
        source=StockMovement.Source.SYSTEM,
        created_by=user,
        note=note,
        on_hand_after=new_on_hand,
    )
    if reference is not None:
        movement.reference = reference
    movement.save()
    level.on_hand = new_on_hand
    level.save(update_fields=["on_hand", "updated_at"])
    return movement


@transaction.atomic
def receive_purchase(variant, warehouse, quantity, *, reference=None, user=None, note="", reverse=False):
    """Entrada (o salida, si la cantidad es negativa) de mercadería por una compra (RC-09).

    Solo actúa cuando el sistema es el dueño del stock: con Contabilium como dueño devuelve None sin escribir
    nada (regla de oro) y quien llama avisa en pantalla. `reference` es la línea de la compra (cualquier
    modelo): este módulo no importa nada de compras. Anular una compra manda `reverse=True`, que deja el
    movimiento inverso aunque el físico quede por debajo de lo reservado (el original no se borra).
    """
    from apps.core import sources

    if not sources.is_owned_by_system("stock"):
        return None
    return move_on_hand(
        variant,
        warehouse,
        quantity,
        kind=StockMovement.Kind.PURCHASE,
        reference=reference,
        user=user,
        note=note,
        allow_below_reserved=reverse,
    )


class StockError(Exception):
    """Algo que la persona tiene que corregir (el mensaje se muestra tal cual)."""
