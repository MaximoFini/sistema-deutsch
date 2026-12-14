"""Números tal como los escribe la gente en Argentina: 1.234,56 · 1234,56 · 1234.56 · 50.000 (= cincuenta mil)."""

import re
from decimal import Decimal, InvalidOperation

from django import forms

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
    return value


class ArDecimalField(forms.CharField):
    """Campo de importe o cantidad en formato argentino. Vacío = None."""

    def __init__(self, label_text="El valor", **kwargs):
        self.label_text = label_text
        super().__init__(**kwargs)

    def to_python(self, value):
        value = super().to_python(value)
        return parse_ar(value, self.label_text) if value else None
