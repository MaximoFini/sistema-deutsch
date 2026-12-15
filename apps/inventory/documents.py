"""Ajustes y transferencias de stock como documentos (RC-13, DDEV-111).

Todo pasa por `services.move_on_hand`, que deja el movimiento. Mientras la fuente de verdad del stock sea
Contabilium (regla de oro, hasta el corte de RC-14) estas operaciones se rechazan: el stock se corrige allá.
"""

import csv
import io
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.audit import services as audit
from apps.catalog.models import Variant
from apps.core import sources

from . import services
from .models import (
    StockAdjustment,
    StockAdjustmentLine,
    StockLevel,
    StockMovement,
    StockTransfer,
    StockTransferLine,
    Warehouse,
)

StockError = services.StockError

MAX_QUANTITY = Decimal("999999")  # tope de una cantidad por producto en un ajuste o transferencia
MAX_CSV_BYTES = 1_000_000  # un CSV de stock más grande que esto no es un archivo de ajuste razonable
MAX_CSV_ROWS = 5000


@dataclass
class Line:
    variant: Variant
    quantity: Decimal


def _check_owner():
    try:
        sources.ensure_system_owned("stock")
    except sources.SourceOfTruthViolation as exc:
        raise StockError(
            "Por ahora el stock se corrige en Contabilium. Cuando el sistema pase a ser el dueño del stock vas a poder hacerlo acá."
        ) from exc


def _clean_quantity(sku: str, value) -> Decimal:
    try:
        quantity = Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError, AttributeError) as exc:
        raise StockError(f"La cantidad de {sku} no es un número.") from exc
    if not quantity.is_finite():
        raise StockError(f"La cantidad de {sku} no es un número.")
    if abs(quantity) > MAX_QUANTITY:
        raise StockError(f"La cantidad de {sku} es demasiado grande (máximo {MAX_QUANTITY:,.0f}).")
    return quantity


@transaction.atomic
def adjust(*, warehouse: Warehouse, mode: str, lines: list[Line], user, reference="", notes="", request=None):
    """Ajusta el stock físico. REPLACE: la cantidad es el stock nuevo. MODIFY: la cantidad se suma o resta."""
    _check_owner()
    services.assert_can_use_warehouse(user, warehouse)
    if mode not in StockAdjustment.Mode.values:
        raise StockError("Elegí el modo del ajuste.")
    if not warehouse.is_active:
        raise StockError(f"El depósito {warehouse.name} está inactivo.")
    if not lines:
        raise StockError("Agregá al menos un producto.")
    doc = StockAdjustment.objects.create(
        warehouse=warehouse, mode=mode, reference=reference, notes=notes, created_by=user
    )
    summary = []
    for ln in lines:
        quantity = _clean_quantity(ln.variant.sku, ln.quantity)
        if mode == StockAdjustment.Mode.REPLACE and quantity < 0:
            raise StockError(f"El stock nuevo de {ln.variant.sku} no puede ser negativo.")
        level = StockLevel.objects.select_for_update().filter(variant=ln.variant, warehouse=warehouse).first()
        previous = level.on_hand if level else Decimal(0)
        delta = quantity - previous if mode == StockAdjustment.Mode.REPLACE else quantity
        StockAdjustmentLine.objects.create(
            adjustment=doc, variant=ln.variant, entered=quantity, previous=previous, delta=delta
        )
        if mode == StockAdjustment.Mode.MODIFY and previous + delta < 0:
            raise StockError(f"{ln.variant.sku}: hay {previous:g} y querés restar {abs(delta):g}.")
        if delta != 0:
            services.move_on_hand(
                ln.variant, warehouse, delta, kind=StockMovement.Kind.ADJUSTMENT, reference=doc,
                user=user, note=notes or reference or "Ajuste manual",
            )  # fmt: skip
        summary.append({"sku": ln.variant.sku, "antes": str(previous), "diferencia": str(delta)})
    audit.record(
        user, "stock.adjusted", doc, request=request,
        after={"deposito": warehouse.name, "modo": mode, "referencia": reference, "lineas": summary},
    )  # fmt: skip
    return doc


@transaction.atomic
def transfer(
    *,
    origin: Warehouse,
    destination: Warehouse,
    lines: list[Line],
    user,
    reference="",
    notes="",
    request=None,
):
    """Mueve stock entre depósitos: resta del origen y suma en el destino, todo o nada."""
    _check_owner()
    for wh in (origin, destination):
        services.assert_can_use_warehouse(user, wh)
        if not wh.is_active:
            raise StockError(f"El depósito {wh.name} está inactivo.")
    if origin.pk == destination.pk:
        raise StockError("El origen y el destino tienen que ser depósitos distintos.")
    if not lines:
        raise StockError("Agregá al menos un producto.")
    doc = StockTransfer.objects.create(
        origin=origin, destination=destination, reference=reference, notes=notes, created_by=user
    )
    # Dos transferencias a la vez no se traban entre sí: los saldos se bloquean siempre en el mismo orden.
    list(
        StockLevel.objects.select_for_update()
        .filter(warehouse__in=[origin, destination], variant__in=[ln.variant for ln in lines])
        .order_by("warehouse_id", "variant_id")
    )
    summary = []
    for ln in lines:
        quantity = _clean_quantity(ln.variant.sku, ln.quantity)
        if quantity <= 0:
            raise StockError(f"La cantidad de {ln.variant.sku} tiene que ser mayor a 0.")
        level = StockLevel.objects.select_for_update().filter(variant=ln.variant, warehouse=origin).first()
        available = level.available if level else Decimal(0)
        if available < quantity:
            raise StockError(
                f"{ln.variant.sku}: en {origin.name} hay {available:g} disponibles y querés pasar {quantity:g}."
            )
        StockTransferLine.objects.create(transfer=doc, variant=ln.variant, quantity=quantity)
        note = f"Transferencia #{doc.pk}: {origin.name} → {destination.name}"
        services.move_on_hand(
            ln.variant,
            origin,
            -quantity,
            kind=StockMovement.Kind.TRANSFER,
            reference=doc,
            user=user,
            note=note,
        )
        services.move_on_hand(
            ln.variant,
            destination,
            quantity,
            kind=StockMovement.Kind.TRANSFER,
            reference=doc,
            user=user,
            note=note,
        )
        summary.append({"sku": ln.variant.sku, "cantidad": str(quantity)})
    audit.record(
        user, "stock.transferred", doc, request=request,
        after={"origen": origin.name, "destino": destination.name, "referencia": reference, "lineas": summary},
    )  # fmt: skip
    return doc


# ── Importadores CSV (todo o nada, con vista previa) ─────────────────────────


@dataclass
class PreviewRow:
    number: int
    sku: str
    quantity: str
    error: str = ""
    variant: Variant | None = None


def parse_csv(content: str | bytes, *, kind: str) -> list[PreviewRow]:
    """Lee un CSV de `sku;cantidad` (o con coma) y valida cada fila. No escribe nada.

    `kind`: "adjust" (stock nuevo, no negativo), "modify" (suma o resta, con signo) o "transfer" (mayor a 0).
    """
    if len(content) > MAX_CSV_BYTES:
        raise StockError(f"El archivo es demasiado grande (máximo {MAX_CSV_BYTES // 1_000_000} MB).")
    try:
        text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    except UnicodeDecodeError:
        raise StockError("El archivo no se pudo leer: guardalo como CSV en UTF-8.") from None
    if "\x00" in text:
        raise StockError("El archivo tiene caracteres que no se pueden leer. Guardalo de nuevo como CSV.")
    sample = text[:2048]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    try:
        rows = []
        for row in csv.reader(io.StringIO(text), delimiter=delimiter):
            rows.append(row)
            if len(rows) > MAX_CSV_ROWS + 1:  # +1 por el encabezado
                raise StockError(f"El archivo tiene demasiadas filas (máximo {MAX_CSV_ROWS}). Dividilo en partes.")
    except csv.Error:
        raise StockError("El archivo no tiene un formato de CSV válido.") from None
    if rows and rows[0] and rows[0][0].strip().lower() in ("sku", "codigo", "código"):
        rows = rows[1:]
    variants = {
        v.sku.upper(): v for v in Variant.objects.filter(sku__in=[r[0].strip().upper() for r in rows if r])
    }
    result, seen = [], set()
    for i, row in enumerate(rows, start=2):
        if not row or not "".join(row).strip():
            continue
        sku = row[0].strip().upper()
        raw = row[1].strip() if len(row) > 1 else ""
        item = PreviewRow(number=i, sku=sku, quantity=raw)
        variant = variants.get(sku)
        if variant is None:
            item.error = "No existe ese SKU."
        elif sku in seen:
            item.error = "El SKU está repetido en el archivo."
        else:
            try:
                quantity = _clean_quantity(sku, raw)
                if kind == "transfer" and quantity <= 0:
                    item.error = "La cantidad tiene que ser mayor a 0."
                elif kind == "adjust" and quantity < 0:
                    item.error = "El stock no puede ser negativo."
            except StockError as exc:
                item.error = str(exc)
        item.variant = variant
        seen.add(sku)
        result.append(item)
    if not result:
        raise StockError("El archivo no tiene filas.")
    return result


def import_adjustment(content, *, warehouse, user, reference="", request=None):
    rows = parse_csv(content, kind="adjust")
    bad = [r for r in rows if r.error]
    if bad:
        raise StockError(f"Fila {bad[0].number} ({bad[0].sku}): {bad[0].error} No se aplicó ninguna fila.")
    return adjust(
        warehouse=warehouse, mode=StockAdjustment.Mode.REPLACE, user=user, request=request,
        reference=reference or "Importación CSV", lines=[Line(r.variant, Decimal(r.quantity.replace(",", "."))) for r in rows],
    )  # fmt: skip


def import_transfer(content, *, origin, destination, user, reference="", request=None):
    rows = parse_csv(content, kind="transfer")
    bad = [r for r in rows if r.error]
    if bad:
        raise StockError(f"Fila {bad[0].number} ({bad[0].sku}): {bad[0].error} No se aplicó ninguna fila.")
    return transfer(
        origin=origin, destination=destination, user=user, request=request,
        reference=reference or "Importación CSV", lines=[Line(r.variant, Decimal(r.quantity.replace(",", "."))) for r in rows],
    )  # fmt: skip


# ── Depósitos ────────────────────────────────────────────────────────────────


def set_warehouse_active(warehouse: Warehouse, active: bool, *, user, request=None):
    if not active and warehouse.is_default:
        raise StockError(
            "El depósito de reservas no se puede inactivar. Primero elegí otro como depósito por defecto."
        )
    if warehouse.is_active != active:
        warehouse.is_active = active
        warehouse.save(update_fields=["is_active", "updated_at"])
        audit.record(user, "warehouse.updated", warehouse, request=request, after={"activo": active})


def delete_warehouse(warehouse: Warehouse):
    if warehouse.is_default:
        raise StockError("El depósito de reservas no se puede borrar.")
    if warehouse.stock_movements.exists() or warehouse.stock_levels.exists():
        raise StockError("Este depósito ya tiene movimientos. Inactivalo en vez de borrarlo.")
    warehouse.delete()
