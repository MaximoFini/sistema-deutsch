"""Precios, costos y rentabilidad (RC-03).

Nada de acá escribe en Tiendanube ni en Mercado Libre: son precios y costos del sistema. Los precios y
los costos nunca se pisan: cada cambio agrega una fila con usuario y fecha.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.core import sources
from apps.core.safe import MAX_MONEY

from .models import PriceList, PriceListItem, VariantCost, VariantPricing

CENT = Decimal("0.01")
BASE_LIST_CODE = "MINORISTA"  # la lista donde se calcula el precio por costo + rentabilidad


def prices_editable() -> bool:
    """Los precios se editan en el sistema solo si el sistema es su fuente de verdad (hoy es Contabilium)."""
    return sources.is_owned_by_system("price")


def q2(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def current_price(price_list, variant, at=None) -> PriceListItem | None:
    """Precio vigente en un momento dado (por defecto, ahora)."""
    at = at or timezone.now()
    return (
        PriceListItem.objects.filter(price_list=price_list, variant=variant, valid_from__lte=at)
        .order_by("-valid_from", "-id")
        .first()
    )


def current_cost(variant, at=None) -> VariantCost | None:
    at = at or timezone.now()
    return (
        VariantCost.objects.filter(variant=variant, valid_from__lte=at).order_by("-valid_from", "-id").first()
    )


# ── Cálculo ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Quote:
    with_vat: Decimal
    without_vat: Decimal


def round_to(value: Decimal, step: int) -> Decimal:
    if not step:
        return q2(value)
    step = Decimal(step)
    return (Decimal(value) / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step


def compute_price(cost, margin_pct, vat_rate=21, rounding=0, price_with_vat=None) -> Quote | None:
    """Precio por costo y rentabilidad (doc 02, 5.1).

    Con costo: `(costo + costo × rent) × (1 + IVA)`. Sin costo, la rentabilidad se aplica sobre el precio ya
    cargado (con IVA). El redondeo va sobre el precio con IVA y el neto se recalcula desde ahí.
    """
    if margin_pct is None or Decimal(margin_pct) <= 0:
        return None
    factor = 1 + Decimal(vat_rate) / 100
    margin = 1 + Decimal(margin_pct) / 100
    if cost and Decimal(cost) > 0:
        with_vat = Decimal(cost) * margin * factor
    elif price_with_vat and Decimal(price_with_vat) > 0:
        with_vat = Decimal(price_with_vat) * margin
    else:
        return None
    with_vat = round_to(with_vat, rounding)
    return Quote(with_vat=q2(with_vat), without_vat=q2(with_vat / factor))


def price_rounding() -> int:
    from apps.core.company import get_company

    return get_company().price_rounding


# ── Precios ──────────────────────────────────────────────────────────────────


KEEP = object()  # «no tocar el precio promocional vigente»


@transaction.atomic
def set_price(
    price_list,
    variant,
    price,
    vat_rate=21,
    valid_from=None,
    promotional_price=KEEP,
    user=None,
    reason="",
) -> PriceListItem | None:
    """Agrega un precio nuevo solo si cambió respecto del vigente y actualiza las listas automáticas
    que cuelgan de esta lista en el mismo momento."""
    valid_from = valid_from or timezone.now()
    current = current_price(price_list, variant, at=valid_from)
    if promotional_price is KEEP:  # cambiar el precio de lista no borra la promo vigente
        promotional_price = current.promotional_price if current else None
    if (
        current
        and current.price == price
        and current.vat_rate == vat_rate
        and current.promotional_price == promotional_price
    ):
        return None
    item = PriceListItem.objects.create(
        price_list=price_list,
        variant=variant,
        price=price,
        vat_rate=vat_rate,
        valid_from=valid_from,
        promotional_price=promotional_price,
        changed_by=user,
        reason=reason[:120],
    )
    for auto in price_list.automatic_lists.filter(is_active=True):
        if auto.is_automatic:
            _set_automatic_price(auto, variant, item, valid_from, user)
    return item


def automatic_price(auto_list, base_price) -> Decimal:
    value = Decimal(base_price) * (1 + Decimal(auto_list.auto_pct) / 100)
    return max(Decimal(0), round_to(value, price_rounding()))


def _set_automatic_price(auto_list, variant, base_item, valid_from, user):
    set_price(
        auto_list,
        variant,
        automatic_price(auto_list, base_item.price),
        vat_rate=base_item.vat_rate,
        valid_from=valid_from,
        user=user,
        reason=f"Lista automática: {auto_list.auto_pct:+g} % sobre {auto_list.base_list.name}",
    )


@transaction.atomic
def recalculate_automatic_list(auto_list, user=None) -> int:
    """Recalcula toda una lista automática desde su base (al cambiar el porcentaje). Devuelve cuántos precios cambió."""
    changed = 0
    now = timezone.now()
    variant_ids = PriceListItem.objects.filter(price_list=auto_list.base_list).values_list(
        "variant_id", flat=True
    )
    from apps.catalog.models import Variant

    for variant in Variant.objects.filter(pk__in=set(variant_ids)):
        base_item = current_price(auto_list.base_list, variant)
        if base_item and _set_automatic_price_if_changed(auto_list, variant, base_item, now, user):
            changed += 1
    return changed


def _set_automatic_price_if_changed(auto_list, variant, base_item, now, user) -> bool:
    return (
        set_price(
            auto_list,
            variant,
            automatic_price(auto_list, base_item.price),
            vat_rate=base_item.vat_rate,
            valid_from=now,
            user=user,
            reason=f"Lista automática: {auto_list.auto_pct:+g} % sobre {auto_list.base_list.name}",
        )
        is not None
    )


def validate_automatic_list(price_list, base_list, pct) -> None:
    """Una lista automática no puede depender de sí misma ni de otra automática."""
    if base_list is None:
        return
    if base_list.pk == price_list.pk:
        raise ValueError("La lista no puede tomar de base a sí misma.")
    if base_list.is_automatic:
        raise ValueError("La lista base no puede ser a su vez una lista automática.")
    if pct is None:
        raise ValueError("Indicá el porcentaje sobre la lista base.")
    if Decimal(pct) <= Decimal(-100):
        raise ValueError("El porcentaje tiene que ser mayor a -100.")


# ── Costos ───────────────────────────────────────────────────────────────────


@transaction.atomic
def set_cost(variant, cost, *, source=VariantCost.Source.MANUAL, user=None, note="", valid_from=None):
    """Agrega un costo nuevo si cambió. Si la variante tiene rentabilidad, recalcula el precio de la lista base."""
    cost = q2(cost)
    if cost < 0:
        raise ValueError("El costo no puede ser negativo.")
    valid_from = valid_from or timezone.now()
    current = current_cost(variant, at=valid_from)
    if current and current.cost == cost:
        return None
    row = VariantCost.objects.create(
        variant=variant, cost=cost, source=source, changed_by=user, note=note[:200], valid_from=valid_from
    )
    reprice_from_cost(variant, user=user)
    return row


def weighted_average(on_hand, current_unit_cost, qty_in, unit_cost_in) -> Decimal:
    """Costo promedio ponderado: (stock × costo actual + entrada × costo de la entrada) / (stock + entrada)."""
    on_hand = max(Decimal(on_hand), Decimal(0))
    qty_in = Decimal(qty_in)
    if qty_in <= 0:
        raise ValueError("La cantidad que entra tiene que ser mayor a cero.")
    total = on_hand + qty_in
    return q2((on_hand * Decimal(current_unit_cost) + qty_in * Decimal(unit_cost_in)) / total)


def register_purchase_cost(variant, *, on_hand_before, qty_in, unit_cost, user=None, note=""):
    """Actualiza el costo con el promedio ponderado al entrar mercadería (lo usan compras, RC-09)."""
    current = current_cost(variant)
    new = weighted_average(on_hand_before, current.cost if current else 0, qty_in, unit_cost)
    if current is None or Decimal(on_hand_before) <= 0:
        new = q2(unit_cost)
    return set_cost(variant, new, source=VariantCost.Source.PURCHASE, user=user, note=note)


def base_list() -> PriceList | None:
    return PriceList.objects.filter(code=BASE_LIST_CODE).first()


def reprice_from_cost(variant, user=None) -> PriceListItem | None:
    """Si la variante tiene rentabilidad, fija el precio de la lista base por costo + rentabilidad."""
    if not prices_editable():
        return None  # el costo se guarda igual, pero el precio lo sigue cargando Contabilium
    pricing = VariantPricing.objects.filter(variant=variant).first()
    plist = base_list()
    if pricing is None or plist is None or pricing.margin_pct is None:
        return None
    cost = current_cost(variant)
    if (
        cost is None
    ):  # sin costo no hay de dónde partir: aplicar la rentabilidad al precio la compondría en cada guardado
        return None
    quote = compute_price(cost.cost, pricing.margin_pct, pricing.vat_rate, price_rounding())
    if quote is None:
        return None
    return set_price(
        plist,
        variant,
        quote.with_vat,
        vat_rate=pricing.vat_rate,
        user=user,
        reason=f"Costo + {pricing.margin_pct:g} % de rentabilidad",
    )


@transaction.atomic
def save_pricing(variant, *, margin_pct, vat_rate, user=None) -> VariantPricing:
    pricing, _ = VariantPricing.objects.update_or_create(
        variant=variant, defaults={"margin_pct": margin_pct, "vat_rate": vat_rate}
    )
    reprice_from_cost(variant, user=user)
    return pricing


def profitability(variant, price_list=None) -> dict:
    """Costo, precio vigente y rentabilidad real de una variante (sobre el neto sin IVA)."""
    plist = price_list or base_list()
    cost = current_cost(variant)
    item = current_price(plist, variant) if plist else None
    out = {"cost": cost.cost if cost else None, "price": item.price if item else None, "margin_pct": None}
    if cost and item and cost.cost > 0:
        net = Decimal(item.price) / (1 + Decimal(item.vat_rate) / 100)
        out["margin_pct"] = ((net - cost.cost) / cost.cost * 100).quantize(CENT, rounding=ROUND_HALF_UP)
    return out


# ── Aumentos masivos ─────────────────────────────────────────────────────────


@dataclass
class Change:
    variant: object
    before: Decimal | None
    after: Decimal


def mass_changes(variants, *, target, mode, value, price_list=None) -> list[Change]:
    """Calcula (sin guardar) qué cambiaría un aumento masivo. `target`: price o cost. `mode`: percent o amount.

    Un valor negativo descuenta. Sobre una lista automática no se permite: se recalcula sola.
    """
    value = Decimal(value)
    if not value.is_finite() or abs(value) > MAX_MONEY:
        raise ValueError("El valor no es válido.")
    if mode == "percent" and not (Decimal(-100) < value <= Decimal(1000)):
        raise ValueError("El porcentaje tiene que ser mayor a -100 y como mucho 1000.")
    if target == "price":
        if price_list is None:
            raise ValueError("Elegí la lista de precios.")
        if price_list.is_automatic:
            raise ValueError("Una lista automática no se edita: se recalcula sola desde su lista base.")
    elif target != "cost":
        raise ValueError("El aumento es sobre precio o sobre costo.")
    changes = []
    for variant in variants:
        if target == "price":
            item = current_price(price_list, variant)
            before = item.price if item else None
        else:
            row = current_cost(variant)
            before = row.cost if row else None
        if before is None:
            continue
        after = before * (1 + value / 100) if mode == "percent" else before + value
        after = max(Decimal(0), q2(after))
        if after > MAX_MONEY:
            raise ValueError(f"{variant.sku}: el nuevo valor supera el máximo permitido.")
        if after != before:
            changes.append(Change(variant, Decimal(before), after))
    return changes


def changes_hash(changes, *, target, mode="", value="", price_list=None) -> str:
    """Huella del cambio: la vista previa y la confirmación tienen que dar la misma, y sirve para no
    aplicar dos veces el mismo aumento."""
    import hashlib

    parts = [target, str(mode), str(value), str(price_list.pk if price_list else "")]
    parts += [f"{c.variant.pk}:{c.before}:{c.after}" for c in changes]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def cost_change_reprices(changes) -> int:
    """Cuántas variantes con rentabilidad cargada van a cambiar también su precio al cambiar el costo."""
    ids = [c.variant.pk for c in changes]
    return VariantPricing.objects.filter(variant_id__in=ids, margin_pct__isnull=False).count()


@transaction.atomic
def apply_mass_changes(changes, *, target, price_list=None, user=None, label="") -> int:
    for ch in changes:
        if target == "price":
            item = current_price(price_list, ch.variant)
            set_price(
                price_list,
                ch.variant,
                ch.after,
                vat_rate=item.vat_rate if item else 21,
                user=user,
                reason=label or "Aumento masivo",
            )
        else:
            set_cost(ch.variant, ch.after, source=VariantCost.Source.MASS_UPDATE, user=user, note=label)
    return len(changes)
