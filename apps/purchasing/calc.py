"""Cálculos de una compra (doc 04, §5.3 y §5.4). Sin base de datos: todo Decimal, redondeo al centavo.

Decisión del usuario (difiere de Contabilium): el descuento global se reparte PROPORCIONAL entre las alícuotas
según su importe, no en partes iguales. Con gravado 21 % $100.000, gravado 10,5 % $50.000 y descuento
$10.000, el IVA propuesto es $24.500,00 (Contabilium daría $24.675).
"""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal(0)
VAT_TOLERANCE = Decimal(1)


def q2(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def vat_by_rate(taxed: dict, global_discount=0) -> dict:
    """IVA propuesto por alícuota. `taxed`: {alícuota: neto gravado}. El descuento se reparte proporcional."""
    taxed = {Decimal(r): Decimal(v) for r, v in taxed.items() if Decimal(v) > 0}
    base = sum(taxed.values(), ZERO)
    discount = min(Decimal(global_discount or 0), base)
    out = {}
    for rate, amount in taxed.items():
        share = discount * amount / base if base else ZERO
        out[rate] = (amount - share) * rate / 100
    return out


def proposed_vat(taxed: dict, global_discount=0) -> Decimal:
    """IVA que propone la pantalla: suma por alícuota del neto menos su parte del descuento, al centavo."""
    return q2(sum(vat_by_rate(taxed, global_discount).values(), ZERO))


def vat_is_acceptable(entered, proposed) -> bool:
    """El IVA cargado puede apartarse como mucho $1 del calculado. Si el cálculo da 0, tiene que ser 0."""
    entered, proposed = Decimal(entered), Decimal(proposed)
    if proposed == 0:
        return entered == 0
    return abs(entered - proposed) <= VAT_TOLERANCE


def discount_equivalent(d1=0, d2=0, d3=0, mode="accumulate") -> Decimal:
    """% de descuento equivalente de D1, D2 y D3. Acumulable: suma. Cascada: 1 − (1−D1)(1−D2)(1−D3).

    10 / 5 / 2 → 17,00 % acumulable y 16,21 % en cascada.
    """
    ds = [Decimal(d or 0) for d in (d1, d2, d3)]
    if mode == "cascade":
        keep = Decimal(1)
        for d in ds:
            keep *= 1 - d / 100
        return ((1 - keep) * 100).quantize(CENT, rounding=ROUND_HALF_UP)
    return sum(ds, ZERO)


def line_net(quantity, unit_cost, bonus_pct=0, d1=0, d2=0, d3=0, mode="accumulate") -> Decimal:
    """Subtotal s/IVA = cantidad × costo × (1 − bonificación) × (1 − descuento equivalente)."""
    equiv = discount_equivalent(d1, d2, d3, mode)
    value = Decimal(quantity) * Decimal(unit_cost) * (1 - Decimal(bonus_pct or 0) / 100) * (1 - equiv / 100)
    return q2(value)


def line_vat(net, vat_rate) -> Decimal:
    return q2(Decimal(net) * Decimal(vat_rate) / 100)


def totals(
    *,
    taxed: dict,
    untaxed=0,
    exempt=0,
    undiscriminated=0,
    global_discount=0,
    vat=0,
    iibb=0,
    vat_perception=0,
    national=0,
    municipal=0,
    internal=0,
    other=0,
    rg5329=0,
) -> dict:
    """importes = gravados + no gravado + exento + importe sin discriminar − descuento; total = importes + impuestos."""
    amounts = (
        sum((Decimal(v) for v in taxed.values()), ZERO)
        + Decimal(untaxed or 0)
        + Decimal(exempt or 0)
        + Decimal(undiscriminated or 0)
        - Decimal(global_discount or 0)
    )
    taxes = sum(
        (Decimal(v or 0) for v in (vat, iibb, vat_perception, national, municipal, internal, other, rg5329)),
        ZERO,
    )
    return {"amounts": q2(amounts), "taxes": q2(taxes), "total": q2(amounts + taxes)}
