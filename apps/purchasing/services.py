"""Servicios de compras (RC-09): alta, edición, anulación, efectos en stock y costo, asiento y saldo del proveedor.

Reglas que importan (doc 04):
- No se repite tipo + número para el mismo proveedor; TC > 0; total > 0.
- El IVA se propone con el descuento global repartido PROPORCIONAL entre las alícuotas y se puede corregir ±$1.
- Con líneas, la compra suma stock (si el sistema es dueño del stock), deja un costo nuevo en el historial de
  RC-03 y las notas de crédito restan stock. Con Contabilium como dueño del stock se guarda sin mover nada.
- Una compra con efectos no se edita ni se borra: se anula (movimiento inverso, contraasiento) y no se pierde nada.
- Un fallo contable NUNCA impide guardar: el asiento queda pendiente con aviso (lo resuelve el motor de RC-02).
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.utils import timezone

from apps.alerts import services as alerts
from apps.audit import services as audit
from apps.core import sources
from apps.core.company import get_company
from apps.core.safe import MAX_MONEY, MAX_QUANTITY
from apps.inventory import services as inventory
from apps.inventory.models import StockLevel, StockMovement
from apps.pricing import services as pricing
from apps.pricing.models import VariantCost

from . import calc
from .constants import (
    DOC_LABELS,
    TAXED_RATES,
    allowed_types,
    discriminates_vat,
    is_credit_note,
    sign,
)
from .models import Purchase, PurchaseIibb, PurchaseLine, Supplier

logger = logging.getLogger(__name__)
ZERO = Decimal(0)
RATE_FIELD = {
    Decimal("2.5"): "taxed_2_5",
    Decimal("5"): "taxed_5",
    Decimal("10.5"): "taxed_10_5",
    Decimal("21"): "taxed_21",
    Decimal("27"): "taxed_27",
}
MONEY_FIELDS = (
    "untaxed",
    "exempt",
    "undiscriminated",
    "global_discount",
    "vat_perception",
    "rg5329",
    "national_tax",
    "municipal_tax",
    "internal_tax",
    "other_tax",
)


class PurchaseError(Exception):
    """Algo que la persona tiene que corregir. `errors` es la lista de mensajes para mostrar."""

    def __init__(self, errors):
        self.errors = [errors] if isinstance(errors, str) else list(errors)
        super().__init__(" ".join(self.errors))


class LineInput:
    def __init__(
        self,
        *,
        variant=None,
        description="",
        quantity=0,
        unit_cost=0,
        bonus_pct=0,
        discount_1=0,
        discount_2=0,
        discount_3=0,
        vat_rate=21,
        order_line=None,
    ):
        self.variant = variant
        self.description = description
        self.quantity = Decimal(quantity)
        self.unit_cost = Decimal(unit_cost)
        self.bonus_pct = Decimal(bonus_pct)
        self.discount_1 = Decimal(discount_1)
        self.discount_2 = Decimal(discount_2)
        self.discount_3 = Decimal(discount_3)
        self.vat_rate = Decimal(vat_rate)
        self.order_line = order_line
        self.net = ZERO
        self.vat = ZERO


def stock_managed_here() -> bool:
    """True si el sistema es el dueño del stock: solo entonces una compra mueve stock."""
    return sources.is_owned_by_system("stock")


def offered_types(supplier: Supplier | None) -> list[tuple[str, str]]:
    """Tipos de comprobante que se ofrecen para un proveedor según la condición de IVA de Deutsch."""
    company = get_company().vat_condition
    codes = allowed_types(company, supplier.vat_condition if supplier else "RI")
    return [(c, DOC_LABELS[c]) for c in codes]


def discriminates(doc_type: str) -> bool:
    return discriminates_vat(get_company().vat_condition, doc_type)


# ── Cálculo y validación ─────────────────────────────────────────────────────


def compute(
    data: dict, lines: list[LineInput], iibb: list[tuple[str, Decimal]], *, discriminate: bool
) -> dict:
    """Normaliza los importes de la compra y devuelve los campos listos para guardar.

    `data` trae los importes cargados (`taxed_21`, `untaxed`, `vat_amount` o None…). Con líneas, los importes por
    alícuota salen de ellas. Devuelve además `proposed_vat`.
    """
    out = {name: Decimal(data.get(name) or 0) for name in (*MONEY_FIELDS, *RATE_FIELD.values())}
    mode = data.get("discount_mode") or Purchase.DiscountMode.ACCUMULATE
    if lines:
        for field in (*RATE_FIELD.values(), *MONEY_FIELDS):
            out[field] = ZERO
        for line in lines:
            line.net = calc.line_net(
                line.quantity,
                line.unit_cost,
                line.bonus_pct,
                line.discount_1,
                line.discount_2,
                line.discount_3,
                mode,
            )
            line.vat = calc.line_vat(line.net, line.vat_rate)
            if line.vat_rate in RATE_FIELD:
                out[RATE_FIELD[line.vat_rate]] += line.net
            else:
                out["untaxed"] += line.net
        proposed = calc.q2(sum((ln.vat for ln in lines), ZERO)) if discriminate else ZERO
        out["vat_perception"] = Decimal(data.get("vat_perception") or 0)
        for field in ("rg5329", "national_tax", "municipal_tax", "internal_tax", "other_tax"):
            out[field] = Decimal(data.get(field) or 0)
    elif discriminate:
        out["undiscriminated"] = ZERO
        taxed = {rate: out[field] for rate, field in RATE_FIELD.items()}
        proposed = calc.proposed_vat(taxed, out["global_discount"])
    else:  # no discrimina IVA: un único importe, sin IVA ni gravados (doc 04, 5.2)
        for field in (*RATE_FIELD.values(), "untaxed", "exempt"):
            out[field] = ZERO
        proposed = ZERO
    entered = data.get("vat_amount")
    out["vat_amount"] = proposed if entered in (None, "") else Decimal(entered)
    out["iibb_total"] = sum((Decimal(a) for _, a in iibb), ZERO)
    taxed = {rate: out[field] for rate, field in RATE_FIELD.items()}
    t = calc.totals(
        taxed=taxed,
        untaxed=out["untaxed"],
        exempt=out["exempt"],
        undiscriminated=out["undiscriminated"],
        global_discount=out["global_discount"],
        vat=out["vat_amount"],
        iibb=out["iibb_total"],
        vat_perception=out["vat_perception"],
        national=out["national_tax"],
        municipal=out["municipal_tax"],
        internal=out["internal_tax"],
        other=out["other_tax"],
        rg5329=out["rg5329"],
    )
    out.update(amounts_total=t["amounts"], taxes_total=t["taxes"], total=t["total"], proposed_vat=proposed)
    return out


def _validate(*, supplier, fields, lines, iibb, warehouse, computed, instance=None) -> list[str]:
    errors = []
    if supplier is None:
        errors.append("Elegí el proveedor.")
        return errors
    if instance is None and not supplier.is_active:
        errors.append(f"El proveedor «{supplier}» está inactivo.")
    doc_type = fields.get("doc_type")
    if doc_type not in dict(offered_types(supplier)):
        errors.append(
            f"El tipo «{DOC_LABELS.get(doc_type, doc_type or '—')}» no corresponde a un proveedor con condición "
            f"«{supplier.get_vat_condition_display()}»."
        )
    number = fields.get("number", "")
    if not number:
        errors.append("Falta el número del comprobante.")
    elif len(number) > 13:
        errors.append("El número del comprobante tiene hasta 13 caracteres.")
    elif doc_type:
        dup = Purchase.objects.filter(supplier=supplier, doc_type=doc_type, number=number)
        if instance is not None:
            dup = dup.exclude(pk=instance.pk)
        if dup.exists():
            errors.append(
                f"Ya cargaste {DOC_LABELS.get(doc_type, doc_type)} {number} de este proveedor: no se repite."
            )
    if not fields.get("issued_on"):
        errors.append("Falta la fecha de emisión.")
    if not fields.get("accounting_date"):
        errors.append("Falta la fecha contable.")
    issued = fields.get("issued_on")
    for key, label in (("due_1", "primer"), ("due_2", "segundo")):
        due = fields.get(key)
        if due and issued and due < issued:
            errors.append(f"El {label} vencimiento no puede ser anterior a la emisión.")
    if fields.get("due_1") and fields.get("due_2") and fields["due_2"] < fields["due_1"]:
        errors.append("El segundo vencimiento no puede ser anterior al primero.")
    rate = fields.get("exchange_rate")
    if rate is None or Decimal(rate) <= 0:
        errors.append("El tipo de cambio tiene que ser mayor a 0.")
    if fields.get("currency") == "ARS" and rate is not None and Decimal(rate) != 1:
        errors.append("En pesos el tipo de cambio es 1.")
    for name in (*MONEY_FIELDS, *RATE_FIELD.values()):
        if Decimal(computed.get(name) or 0) < 0:
            errors.append("Los importes no pueden ser negativos.")
            break
    seen = set()
    for jurisdiction, amount in iibb:
        if jurisdiction in seen:
            errors.append(f"La jurisdicción {jurisdiction} está repetida en las percepciones de IIBB.")
        seen.add(jurisdiction)
        if Decimal(amount) <= 0:
            errors.append(f"El importe de IIBB de {jurisdiction} tiene que ser mayor a 0.")
    if computed["amounts_total"] < 0:
        errors.append("El descuento global no puede ser mayor que los importes.")
    if computed["total"] <= 0:
        errors.append("El importe debe ser mayor a 0.")
    if any(abs(Decimal(v or 0)) > MAX_MONEY for v in (*computed.values(),) if isinstance(v, (int, Decimal))):
        errors.append("Algún importe o el total supera el máximo permitido.")
    if rate is not None and Decimal(rate) > Decimal("9999999999"):
        errors.append("El tipo de cambio es demasiado grande.")
    entered = fields.get("vat_amount")
    if entered not in (None, "") and not calc.vat_is_acceptable(entered, computed["proposed_vat"]):
        if computed["proposed_vat"] == 0:
            errors.append("El IVA calculado es $0: el IVA cargado tiene que ser 0.")
        else:
            errors.append(
                "El IVA solo puede apartarse $1 del calculado "
                f"(calculado: {computed['proposed_vat']:.2f}, cargado: {Decimal(entered):.2f})."
            )
    if lines:
        if warehouse is None:
            errors.append("Elegí el depósito: es obligatorio cuando la compra tiene productos.")
        discriminate = discriminates(doc_type) if doc_type else False
        for i, line in enumerate(lines, start=1):
            if not (line.description or line.variant):
                errors.append(f"Línea {i}: falta la descripción o el producto.")
            if line.quantity <= 0:
                errors.append(f"Línea {i}: la cantidad tiene que ser mayor a 0.")
            if line.unit_cost < 0:
                errors.append(f"Línea {i}: el costo no puede ser negativo.")
            if line.quantity > MAX_QUANTITY:
                errors.append(f"Línea {i}: la cantidad es demasiado grande.")
            if line.unit_cost > MAX_MONEY:
                errors.append(f"Línea {i}: el costo es demasiado grande.")
            for label, value in (
                ("la bonificación", line.bonus_pct),
                ("D1", line.discount_1),
                ("D2", line.discount_2),
                ("D3", line.discount_3),
            ):
                if not (0 <= value <= 100):
                    errors.append(f"Línea {i}: {label} va de 0 a 100 %.")
            if line.vat_rate not in (Decimal(0), *TAXED_RATES):
                errors.append(f"Línea {i}: el IVA tiene que ser 0, 2,5, 5, 10,5, 21 o 27 %.")
            elif line.vat_rate > 0 and not discriminate:
                errors.append(
                    f"Línea {i}: este tipo de comprobante no discrimina IVA: dejá el IVA de la línea en 0 %."
                )
    return errors


# ── Alta, edición y baja ─────────────────────────────────────────────────────


def _clean_fields(fields: dict) -> dict:
    out = dict(fields)
    out["number"] = (out.get("number") or "").strip()
    return out


def _save_attachment(purchase: Purchase, upload) -> None:
    if upload:
        purchase.attachment = upload
        purchase.attachment_name = getattr(upload, "name", "")[:200]


def _write(purchase, fields, computed, lines, iibb, upload, user):
    for name in (
        "supplier", "doc_type", "number", "issued_on", "accounting_date", "due_1", "due_2", "currency",
        "exchange_rate", "rubro", "category", "notes", "warehouse", "discount_mode", "order",
    ):  # fmt: skip
        if name in fields:
            setattr(purchase, name, fields[name])
    for name in (
        *RATE_FIELD.values(), *MONEY_FIELDS, "vat_amount", "iibb_total", "amounts_total", "taxes_total", "total"
    ):  # fmt: skip
        setattr(purchase, name, computed[name])
    if not lines:
        purchase.warehouse = None
    _save_attachment(purchase, upload)
    if purchase.pk is None and user is not None and getattr(user, "pk", None):
        purchase.created_by = user
    purchase.save()
    purchase.iibb.all().delete()
    PurchaseIibb.objects.bulk_create(
        PurchaseIibb(purchase=purchase, jurisdiction=j, amount=calc.q2(a)) for j, a in iibb
    )
    purchase.lines.all().delete()
    for line in lines:
        PurchaseLine.objects.create(
            purchase=purchase, variant=line.variant, order_line=line.order_line,
            description=(line.description or str(line.variant))[:500], quantity=line.quantity,
            unit_cost=line.unit_cost, bonus_pct=line.bonus_pct, discount_1=line.discount_1,
            discount_2=line.discount_2, discount_3=line.discount_3, vat_rate=line.vat_rate,
            net=line.net, vat=line.vat,
        )  # fmt: skip


def _prepare(fields, lines, iibb, supplier, warehouse, instance=None):
    fields = _clean_fields(fields)
    iibb = [(j.strip(), Decimal(a)) for j, a in iibb]
    doc_type = fields.get("doc_type") or ""
    discriminate = discriminates(doc_type) if doc_type else False
    computed = compute(fields, lines, iibb, discriminate=discriminate)
    errors = _validate(
        supplier=supplier, fields=fields, lines=lines, iibb=iibb, warehouse=warehouse, computed=computed,
        instance=instance,
    )  # fmt: skip
    if errors:
        raise PurchaseError(errors)
    return fields, iibb, computed


def preview(fields: dict, lines: list[LineInput], iibb) -> dict:
    """Totales de la compra sin guardar nada (botón «Calcular»). No valida: solo calcula."""
    doc_type = fields.get("doc_type") or ""
    iibb = [(j, Decimal(a)) for j, a in iibb if Decimal(a) > 0]
    return compute(
        {**fields, "vat_amount": None},
        lines,
        iibb,
        discriminate=discriminates(doc_type) if doc_type else False,
    )


@transaction.atomic
def create_purchase(*, supplier, fields: dict, lines=(), iibb=(), upload=None, user=None, request=None):
    """Guarda una compra nueva y devuelve `(compra, avisos)`. Levanta `PurchaseError` si algo no cierra."""
    lines = list(lines)
    warehouse = fields.get("warehouse")
    if warehouse is not None and lines:
        inventory.assert_can_use_warehouse(user, warehouse)
    fields, iibb, computed = _prepare(fields, lines, iibb, supplier, warehouse)
    purchase = Purchase(supplier=supplier)
    try:
        with transaction.atomic():
            _write(purchase, fields, computed, lines, iibb, upload, user)
    except IntegrityError:
        raise PurchaseError("Ya cargaste ese comprobante de este proveedor: no se repite.") from None
    notices = _apply_effects(purchase, user)
    audit.record(
        user, "purchasing.purchase_created", purchase, request=request,
        after={"comprobante": str(purchase), "proveedor": str(supplier), "total": str(purchase.total)},
    )  # fmt: skip
    return purchase, notices


@transaction.atomic
def update_purchase(
    purchase, *, supplier, fields: dict, lines=(), iibb=(), upload=None, user=None, request=None
):
    purchase = Purchase.objects.select_for_update(of=("self",)).get(pk=purchase.pk)
    if purchase.is_voided:
        raise PurchaseError("La compra está anulada: no se edita.")
    if purchase.effects_applied:
        raise PurchaseError(
            "Esta compra ya movió stock, costo o dejó un asiento: no se edita. Anulala y cargá una nueva "
            "(con «Duplicar» te queda armada)."
        )
    lines = list(lines)
    warehouse = fields.get("warehouse")
    if warehouse is not None and lines:
        inventory.assert_can_use_warehouse(user, warehouse)
    fields, iibb, computed = _prepare(fields, lines, iibb, supplier, warehouse, instance=purchase)
    before = {"total": str(purchase.total), "numero": purchase.number}
    purchase.supplier = supplier
    try:
        with transaction.atomic():
            _write(purchase, fields, computed, lines, iibb, upload, user)
    except IntegrityError:
        raise PurchaseError("Ya cargaste ese comprobante de este proveedor: no se repite.") from None
    notices = _apply_effects(purchase, user)
    audit.record(
        user, "purchasing.purchase_updated", purchase, request=request, before=before,
        after={"total": str(purchase.total), "numero": purchase.number},
    )  # fmt: skip
    return purchase, notices


@transaction.atomic
def update_limited(purchase, *, fields: dict, upload=None, user=None, request=None):
    """Una compra con efectos solo admite cambiar vencimientos, rubro, categoría, observaciones y el adjunto."""
    purchase = Purchase.objects.select_for_update(of=("self",)).get(pk=purchase.pk)
    if purchase.is_voided:
        raise PurchaseError("La compra está anulada: no se edita.")
    errors = []
    due_1, due_2 = fields.get("due_1"), fields.get("due_2")
    if due_1 and due_1 < purchase.issued_on or due_2 and due_2 < purchase.issued_on:
        errors.append("Los vencimientos no pueden ser anteriores a la emisión.")
    if due_1 and due_2 and due_2 < due_1:
        errors.append("El segundo vencimiento no puede ser anterior al primero.")
    if errors:
        raise PurchaseError(errors)
    for name in ("due_1", "due_2", "rubro", "category", "notes"):
        if name in fields:
            setattr(purchase, name, fields[name])
    _save_attachment(purchase, upload)
    purchase.save()
    audit.record(
        user, "purchasing.purchase_updated", purchase, request=request, after={"cambios": "datos complementarios"}
    )  # fmt: skip
    return purchase


def can_delete(purchase) -> bool:
    return not purchase.effects_applied and not purchase.is_voided


@transaction.atomic
def delete_purchase(purchase, *, user, request=None) -> None:
    purchase = Purchase.objects.select_for_update(of=("self",)).get(pk=purchase.pk)
    if not can_delete(purchase):
        raise PurchaseError(
            "Esta compra ya tiene efectos (stock, costo o asiento) o está anulada: no se borra, se anula."
        )
    _resolve_pending(purchase)
    audit.record(
        user, "purchasing.purchase_deleted", purchase, request=request,
        before={"comprobante": str(purchase), "proveedor": str(purchase.supplier), "total": str(purchase.total)},
    )  # fmt: skip
    purchase.delete()


@transaction.atomic
def void_purchase(purchase, *, reason: str, user, request=None) -> list[str]:
    """Anula la compra: movimiento de stock inverso, contraasiento y la compra queda a la vista como anulada."""
    reason = (reason or "").strip()
    if not reason:
        raise PurchaseError("El motivo de la anulación es obligatorio.")
    purchase = (
        Purchase.objects.select_for_update(of=("self",))
        .select_related("supplier", "warehouse")
        .get(pk=purchase.pk)
    )
    if purchase.is_voided:
        raise PurchaseError("La compra ya está anulada.")
    _gate_closed_period(purchase, user)
    notices: list[str] = []
    ct = ContentType.objects.get_for_model(PurchaseLine)
    for line in purchase.lines.select_related("variant"):
        if line.variant is None or purchase.warehouse is None:
            continue
        moved = (
            StockMovement.objects.filter(
                reference_type=ct,
                reference_id=str(line.pk),
                kind=StockMovement.Kind.PURCHASE,
                affects="on_hand",
            ).aggregate(q=Sum("quantity"))["q"]
            or ZERO
        )
        if moved:
            inventory.receive_purchase(
                line.variant, purchase.warehouse, -moved, reference=line, user=user, reverse=True,
                note=f"Anulación de {purchase.short_label} {purchase.number}"[:255],
            )  # fmt: skip
    notices += _reverse_accounting(purchase, reason, user, request)
    purchase.status = Purchase.Status.VOIDED
    purchase.voided_at = timezone.now()
    purchase.voided_by = user if getattr(user, "pk", None) else None
    purchase.void_reason = reason[:300]
    purchase.save(update_fields=["status", "voided_at", "voided_by", "void_reason", "updated_at"])
    audit.record(
        user, "purchasing.purchase_voided", purchase, request=request,
        before={"total": str(purchase.total)}, after={"motivo": reason},
    )  # fmt: skip
    notices += _recalculate_costs_without(purchase, user, request)
    return notices


def _gate_closed_period(purchase: Purchase, user) -> None:
    """Anular deja un contraasiento y marca el asiento original como revertido: si ese asiento está en un período
    cerrado, solo el Administrador puede (se valida antes de mover nada)."""
    from apps.accounting import services as accounting

    if not accounting.enabled() or not getattr(user, "pk", None):
        return
    entry = accounting._live_entry(purchase.source_key)
    if entry is None:
        return
    try:
        accounting.check_period(entry.date, timezone.localdate(), user=user, record=False)
    except accounting.PeriodClosed as exc:
        raise PurchaseError(str(exc)) from None


def _recalculate_costs_without(purchase: Purchase, user, request=None) -> list[str]:
    """Al anular, el costo promedio de cada variante se recalcula como si esa compra no hubiera existido.

    Se rehace el promedio ponderado desde el costo que había antes de la compra, recorriendo en orden las
    entradas y salidas de stock posteriores (sin contar las de esta compra). Lo ya vendido NO se toca: las
    ventas pasadas guardan el costo con el que salieron. Si hubo salidas después de la compra, se avisa.
    Si lo recibido ya se consumió (el stock sin esta compra quedaría negativo) el stock se toma en cero, así
    que el costo nunca queda negativo ni raro; sin entradas posteriores vuelve al costo anterior. Si alguien
    cargó el costo a mano después, no se pisa.
    """
    if not purchase.effects_applied or purchase.is_credit_note:
        return []
    notices: list[str] = []
    seen: set[int] = set()
    for line in purchase.lines.select_related("variant"):
        if line.variant is None or line.quantity <= 0 or line.variant_id in seen:
            continue
        seen.add(line.variant_id)
        notices += _recalculate_variant_cost(purchase, line.variant, user, request)
    return notices


def _line_cost(line: PurchaseLine, purchase: Purchase) -> Decimal:
    return line.net / line.quantity * purchase.exchange_rate


def _recalculate_variant_cost(purchase: Purchase, variant, user, request) -> list[str]:
    ct = ContentType.objects.get_for_model(PurchaseLine)
    own_ids = {str(pk) for pk in purchase.lines.values_list("pk", flat=True)}
    moves = StockMovement.objects.filter(variant=variant, affects="on_hand")
    own_first = moves.filter(reference_type=ct, reference_id__in=own_ids).order_by("created_at").first()
    start = min(purchase.created_at, own_first.created_at) if own_first else purchase.created_at
    owned = stock_managed_here() and not inventory.is_service(variant)
    base = pricing.current_cost(variant, at=start)
    base_cost = base.cost if base else None
    name = f"{purchase.short_label} {purchase.number}"
    notices: list[str] = []

    # Salidas posteriores a la compra (ventas, ajustes): salieron con el costo de esta compra.
    out_units, out_count = ZERO, 0
    later = []
    if owned:
        later = [
            m for m in moves.filter(created_at__gte=start).order_by("created_at", "id")
            if not (m.reference_type_id == ct.pk and m.reference_id in own_ids)
        ]  # fmt: skip
        for m in later:
            if m.quantity < 0 and m.kind != StockMovement.Kind.PURCHASE:
                out_units += -m.quantity
                out_count += 1
    if out_count:
        text = (
            f"{variant.sku}: después de la compra {name} hubo {out_count} salida(s) de stock "
            f"({out_units:g} u.) con el costo de esa compra. Esas ventas no se tocan: quedan como salieron."
        )
        notices.append(text)
        alerts.emit(
            "purchasing.void_with_sales", title=f"Anulaste una compra con ventas posteriores: {variant.sku}",
            body=text, link_url=f"/compras/{purchase.pk}/",
            dedupe_key=f"purchasing:void:{purchase.pk}:{variant.pk}",
        )  # fmt: skip

    manual_after = VariantCost.objects.filter(
        variant=variant, valid_from__gt=start,
        source__in=[VariantCost.Source.MANUAL, VariantCost.Source.MASS_UPDATE, VariantCost.Source.IMPORT],
    ).exists()  # fmt: skip
    if manual_after:
        notices.append(
            f"{variant.sku}: el costo se cargó a mano después de esa compra, así que no lo recalculamos."
        )
        new_cost = None
    elif owned:
        stock = _on_hand_total(variant) - sum((m.quantity for m in later), ZERO)
        stock = max(stock, ZERO)  # lo recibido ya consumido no deja stock negativo: se parte de cero
        cost = base_cost
        line_ids = {m.reference_id for m in later if m.reference_type_id == ct.pk}
        lines = {
            str(ln.pk): ln for ln in PurchaseLine.objects.filter(pk__in=line_ids).select_related("purchase")
        }
        for m in later:
            ln = lines.get(m.reference_id) if m.reference_type_id == ct.pk else None
            if ln is not None and ln.purchase.is_voided:
                continue  # compra anulada: su entrada y su salida se compensan
            if ln is not None and m.quantity > 0 and not ln.purchase.is_credit_note and ln.quantity > 0:
                unit = _line_cost(ln, ln.purchase)
                if cost is None or stock <= 0:
                    cost = pricing.q2(unit)
                else:
                    cost = pricing.weighted_average(stock, cost, m.quantity, unit)
            stock = max(stock + m.quantity, ZERO)
        new_cost = cost
    else:  # el stock lo lleva Contabilium: el costo es el de la última compra que sigue vigente
        newer = (
            PurchaseLine.objects.filter(variant=variant, quantity__gt=0, purchase__created_at__gt=start)
            .exclude(purchase=purchase)
            .exclude(purchase__status=Purchase.Status.VOIDED)
            .select_related("purchase").order_by("purchase__created_at", "pk")
        )  # fmt: skip
        newer = [ln for ln in newer if not ln.purchase.is_credit_note]
        new_cost = pricing.q2(_line_cost(newer[-1], newer[-1].purchase)) if newer else base_cost

    if not manual_after and new_cost is None:
        notices.append(
            f"{variant.sku}: no había un costo anterior a esa compra, así que el costo quedó como estaba. "
            "Revisalo en Precios."
        )
    elif new_cost is not None and new_cost >= 0:
        current = pricing.current_cost(variant)
        row = pricing.set_cost(
            variant, new_cost, source=VariantCost.Source.PURCHASE, user=user,
            note=f"Anulación de {name}: costo recalculado sin esa compra"[:200],
        )  # fmt: skip
        if row is not None:
            notices.append(
                f"{variant.sku}: el costo volvió a {new_cost:,.2f} (era {current.cost if current else 0:,.2f}) "
                "porque anulaste esa compra."
            )
    if out_count or notices:
        audit.record(
            user, "purchasing.cost_recalculated", purchase, request=request,
            after={"variante": variant.sku, "costo": str(new_cost) if new_cost is not None else "sin cambios",
                   "salidas_posteriores": out_count},
        )  # fmt: skip
    return notices


# ── Efectos: stock, costo y asiento ──────────────────────────────────────────


def _on_hand_total(variant) -> Decimal:
    return StockLevel.objects.filter(variant=variant).aggregate(q=Sum("on_hand"))["q"] or ZERO


def _apply_effects(purchase: Purchase, user) -> list[str]:
    """Stock y costo de las líneas con producto, y asiento. Devuelve avisos para mostrar."""
    notices: list[str] = []
    variant_lines = [ln for ln in purchase.lines.select_related("variant__product") if ln.variant_id]
    if variant_lines:
        purchase.effects_applied = True
        purchase.save(update_fields=["effects_applied"])
        owned = stock_managed_here()
        if not owned:
            notices.append(
                "El stock lo maneja Contabilium: la compra quedó registrada pero no movió stock. "
                "Los costos sí se actualizaron."
            )
        note = f"{purchase.short_label} {purchase.number} · {purchase.supplier}"[:200]
        for line in variant_lines:
            qty = line.quantity if not purchase.is_credit_note else -line.quantity
            before = _on_hand_total(line.variant)
            if owned and not inventory.is_service(line.variant):
                inventory.receive_purchase(
                    line.variant, purchase.warehouse, qty, reference=line, user=user, note=note
                )
            if purchase.is_credit_note or line.quantity <= 0:
                continue  # una nota de crédito resta stock pero no cambia el costo
            effective = line.net / line.quantity * purchase.exchange_rate  # costo s/IVA en pesos
            if owned and not inventory.is_service(line.variant):
                pricing.register_purchase_cost(
                    line.variant, on_hand_before=before, qty_in=line.quantity, unit_cost=effective,
                    user=user, note=note,
                )  # fmt: skip
            else:
                pricing.set_cost(
                    line.variant, effective, source=VariantCost.Source.PURCHASE, user=user, note=note
                )
    publish_accounting(purchase, user)
    return notices


def _vat_components(purchase: Purchase) -> dict:
    if purchase.lines.exists():
        per_rate: dict[Decimal, Decimal] = {}
        for ln in purchase.lines.all():
            per_rate[ln.vat_rate] = per_rate.get(ln.vat_rate, ZERO) + ln.vat
    else:
        taxed = {rate: getattr(purchase, field) for rate, field in RATE_FIELD.items()}
        per_rate = calc.vat_by_rate(taxed, purchase.global_discount)
    per_rate = {r: calc.q2(v) for r, v in per_rate.items() if r > 0}
    residual = purchase.vat_amount - sum(per_rate.values(), ZERO)  # el IVA se pudo corregir hasta $1
    comps = {
        "vat_21": per_rate.get(Decimal("21"), ZERO),
        "vat_10_5": per_rate.get(Decimal("10.5"), ZERO),
        "vat_27": per_rate.get(Decimal("27"), ZERO),
    }
    covered = [k for k, v in comps.items() if v > 0]
    if residual and covered:
        biggest = max(covered, key=lambda k: comps[k])
        comps[biggest] = calc.q2(comps[biggest] + residual)
    return comps


def accounting_components(purchase: Purchase) -> dict:
    """Componentes del evento `purchase_invoice`. Lo que la regla no tiene cuenta propia (IVA 2,5 y 5 %, otros
    impuestos) va dentro de `net`: así el asiento siempre cierra. El contador lo valida (ver spec)."""
    vat = _vat_components(purchase)
    perc_iva = purchase.vat_perception + purchase.rg5329
    perc_iibb = purchase.iibb_total
    net = purchase.total - sum(vat.values(), ZERO) - perc_iva - perc_iibb
    return {"net": net, **vat, "perc_iva": perc_iva, "perc_iibb": perc_iibb, "total": purchase.total}


def publish_accounting(purchase: Purchase, user=None):
    """Publica el asiento de la compra si el motor está encendido. Nunca levanta: un fallo queda pendiente."""
    if purchase.is_credit_note or purchase.is_voided:
        return None  # el motor todavía no tiene regla de nota de crédito de compra
    try:
        from apps.accounting import services as accounting

        if not accounting.enabled():
            return None
        entry = accounting.post_event(
            accounting.AccountingEvent(
                event_type="purchase_invoice",
                source_key=purchase.source_key,
                occurred_on=purchase.accounting_date,
                description=f"Compra {purchase.short_label} {purchase.number} · {purchase.supplier}"[:200],
                components=accounting_components(purchase),
                currency=purchase.currency,
                exchange_rate=purchase.exchange_rate,
                party=str(purchase.supplier),
            ),
            user=user,
        )
    except Exception:  # un error contable no puede impedir guardar la compra
        logger.exception("No se pudo publicar el asiento de la compra %s", purchase.pk)
        return None
    if entry is not None and not purchase.effects_applied:
        purchase.effects_applied = True
        purchase.save(update_fields=["effects_applied"])
    return entry


def _resolve_pending(purchase: Purchase) -> None:
    try:
        from apps.accounting.models import PendingAccountingEvent

        PendingAccountingEvent.objects.filter(
            source_key=purchase.source_key, resolved_at__isnull=True
        ).update(resolved_at=timezone.now())
    except Exception:  # pragma: no cover - el asiento pendiente no puede frenar la baja
        logger.exception("No se pudo cerrar el asiento pendiente de la compra %s", purchase.pk)


def _reverse_accounting(purchase: Purchase, reason: str, user, request=None) -> list[str]:
    from apps.accounting import services as accounting

    _resolve_pending(purchase)
    try:
        accounting.reverse_event(
            purchase.source_key, reason, timezone.localdate(), user=user, request=request
        )
    except accounting.AccountingError as exc:
        if "No hay un asiento vigente" in str(exc):
            return []
        return [f"La compra se anuló, pero el contraasiento quedó sin hacer: {exc}"]
    return []


# ── Cuenta corriente del proveedor (solo el saldo: los pagos son RC-10) ───────


def _ars(qs):
    expr = ExpressionWrapper(
        F("total") * F("exchange_rate"), output_field=DecimalField(max_digits=18, decimal_places=2)
    )
    return qs.aggregate(s=Sum(expr))["s"] or ZERO


def supplier_balance(supplier: Supplier) -> dict:
    """Saldo en pesos: saldo inicial + compras y notas de débito − notas de crédito (comprobantes vigentes).

    Haber = lo que le debemos (compras y ND); Debe = lo que nos descuenta (NC). Los pagos entran con RC-10.
    """
    active = Purchase.objects.filter(supplier=supplier, status=Purchase.Status.ACTIVE)
    credit_codes = [c for c in DOC_LABELS if is_credit_note(c)]
    haber = calc.q2(_ars(active.exclude(doc_type__in=credit_codes)))
    debe = calc.q2(_ars(active.filter(doc_type__in=credit_codes)))
    opening = Decimal(supplier.opening_balance)
    return {"opening": opening, "debe": debe, "haber": haber, "balance": calc.q2(opening + haber - debe)}


def supplier_statement(supplier: Supplier, limit: int = 100) -> list[dict]:
    """Movimientos de la cuenta corriente (más nuevo arriba) con el saldo después de cada uno."""
    rows = []
    running = Decimal(supplier.opening_balance)
    purchases = Purchase.objects.filter(supplier=supplier, status=Purchase.Status.ACTIVE).order_by(
        "accounting_date", "id"
    )
    for p in purchases:
        amount = p.total_ars
        running += amount * sign(p.doc_type)
        rows.append(
            {
                "purchase": p, "date": p.accounting_date,
                "debe": amount if p.is_credit_note else ZERO,
                "haber": ZERO if p.is_credit_note else amount,
                "balance": running,
            }
        )  # fmt: skip
    return list(reversed(rows))[:limit]


def variant_ids_bought_from(supplier: Supplier) -> list[int]:
    """Variantes que se compraron a un proveedor (compras vigentes): sirve para filtrar el aumento masivo."""
    return list(
        PurchaseLine.objects.filter(purchase__supplier=supplier, purchase__status=Purchase.Status.ACTIVE)
        .exclude(variant__isnull=True)
        .values_list("variant_id", flat=True)
        .distinct()
    )


def today() -> date:
    return timezone.localdate()
