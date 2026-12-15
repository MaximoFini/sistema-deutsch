"""Ayudas de robustez compartidas: valores de formulario que llegan mal escritos nunca deben dar un 500."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

MAX_MONEY = Decimal("999999999999")  # 10**12 - 1: cabe en un DecimalField(14, 2)
MAX_QUANTITY = Decimal("999999999")  # cabe en un DecimalField(12, 3)


def to_int(value, default=None):
    """Entero de un parámetro de URL o formulario. Solo dígitos ASCII (el «²» no es un número)."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    text = str(value if value is not None else "").strip()
    if text.isascii() and text.isdecimal():
        try:
            return int(text)
        except ValueError:
            return default
    return default


def to_decimal(value, *, maximum: Decimal = MAX_MONEY, allow_negative: bool = False, default=None):
    """Decimal finito y acotado, o `default` si no se puede (texto raro, NaN, 1e30, fuera de rango)."""
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return default
    if not number.is_finite() or abs(number) > maximum or (number < 0 and not allow_negative):
        return default
    return number


def csv_safe(value):
    """Evita que Excel ejecute una celda como fórmula (=, +, -, @, tab o salto de línea al comienzo)."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value
