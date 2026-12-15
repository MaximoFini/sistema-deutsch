"""Números tal como los escribe la gente en Argentina: 1.234,56 · 1234,56 · 1234.56 · 50.000 (= cincuenta mil)."""

import re
from decimal import Decimal, InvalidOperation

from django import forms

from apps.core.safe import MAX_MONEY, csv_safe, to_int

THOUSANDS = re.compile(r"^[1-9]\d{0,2}(\.\d{3})+$")


def parse_ar(raw, label="El valor") -> Decimal:
    """Con coma, los puntos son de miles. Sin coma, «50.000» o «1.050» son miles; «12.5» y «0.125» son decimales."""
    text = str(raw or "").strip().replace(" ", "")
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    elif THOUSANDS.match(text):
        text = text.replace(".", "")
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise forms.ValidationError(f"{label} no es un número.") from None
    if not value.is_finite():
        raise forms.ValidationError(f"{label} no es un número.")
    if abs(value) > MAX_MONEY:
        raise forms.ValidationError(f"{label} es demasiado grande.")
    return value


MAX_PK = 2_147_483_647
NUMERIC_TEXT = re.compile(r"^-?[\d.,]+$")


def pk_int(value):
    """Id de un parámetro de URL o formulario: entero seguro para filtrar, o None (nunca un 500)."""
    number = to_int(value)
    return number if number is not None and number <= MAX_PK else None


def csv_cell(value):
    """Celda de CSV: neutraliza fórmulas (=, +, -, @) pero deja pasar los números como «-1.234,50»."""
    if isinstance(value, str) and NUMERIC_TEXT.match(value):
        return value
    return csv_safe(value)


class ArDecimalField(forms.CharField):
    """Campo de importe o cantidad en formato argentino. Vacío = None."""

    def __init__(self, label_text="El valor", **kwargs):
        self.label_text = label_text
        super().__init__(**kwargs)

    def to_python(self, value):
        value = super().to_python(value)
        return parse_ar(value, self.label_text) if value else None
