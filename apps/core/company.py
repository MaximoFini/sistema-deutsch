"""Datos de la empresa: un único lugar para leerlos (RC-01). Facturación, remitos y recibos usan esto."""

import re
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError

from .models import CompanySettings

LOGO_MAX_BYTES = 200 * 1024
LOGO_SIGNATURES = {
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF87a", b"GIF89a"),
}


def get_company() -> CompanySettings:
    company, _ = CompanySettings.objects.get_or_create(pk=1)
    return company


def cuit_is_valid(value: str) -> bool:
    digits = re.sub(r"\D", "", value or "")
    if len(digits) != 11:
        return False
    weights = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    total = sum(int(d) * w for d, w in zip(digits[:10], weights, strict=True))
    check = 11 - total % 11
    check = {11: 0, 10: 9}.get(check, check)
    return check == int(digits[10])


def validate_cuit(value: str) -> str:
    """Devuelve el CUIT solo con dígitos o levanta ValidationError con un mensaje claro."""
    digits = re.sub(r"\D", "", value or "")
    if not digits:
        return ""
    if len(digits) != 11:
        raise ValidationError("El CUIT tiene 11 dígitos (por ejemplo 30-12345678-1).")
    if not cuit_is_valid(digits):
        raise ValidationError("El CUIT no es válido: el dígito verificador no coincide. Revisalo.")
    return digits


def format_cuit(value: str) -> str:
    return f"{value[:2]}-{value[2:10]}-{value[10:]}" if len(value or "") == 11 else value or ""


def validate_logo(file) -> None:
    name = (getattr(file, "name", "") or "").lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in LOGO_SIGNATURES:
        raise ValidationError("El logo tiene que ser JPG, PNG o GIF.")
    if file.size > LOGO_MAX_BYTES:
        raise ValidationError("El logo pesa más de 200 KB. Usá una imagen más liviana.")
    head = file.read(16)
    file.seek(0)
    if not any(head.startswith(sig) for sig in LOGO_SIGNATURES[ext]):
        raise ValidationError("El archivo no es una imagen válida de ese formato.")


def round_total(amount: Decimal, company: CompanySettings | None = None) -> Decimal:
    """Redondea un total según el parámetro de la empresa (sin redondeo = al centavo)."""
    company = company or get_company()
    amount = Decimal(amount)
    if company.rounding == CompanySettings.Rounding.NONE:
        return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    step = Decimal(company.rounding) / Decimal(100)
    return (amount / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step
