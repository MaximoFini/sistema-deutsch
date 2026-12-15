"""Proveedores: exporte a CSV e importación masiva todo-o-nada (RC-09, doc 04 §2.1).

Importación: primera fila de encabezado, punto y coma o coma. Columnas (se reconocen por nombre, sin importar
mayúsculas ni tildes): Razón social, Tipo de documento, Documento (o CUIT), Condición de IVA, Provincia, Plazo de
pago, Email, Teléfono, Código, Etiquetas (separadas por barra) y Saldo inicial. Si UNA fila falla no se guarda
ninguna; la revisión muestra OK o ERROR fila por fila. Un CUIT que ya existe se informa como error.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction

from apps.audit import services as audit
from apps.core.company import validate_cuit
from apps.core.safe import to_decimal

from .constants import DUE_DAYS_CHOICES, PROVINCES
from .models import Supplier
from .numbers import csv_cell, parse_ar

MAX_ROWS = 2000
MAX_BYTES = 2 * 1024 * 1024  # un padrón de 2000 proveedores pesa unos pocos cientos de KB
HEADER = [
    "Razón social", "Nombre de fantasía", "Tipo de documento", "Documento", "Condición de IVA", "Provincia",
    "Localidad", "Domicilio", "Plazo de pago", "Email", "Teléfono", "Código", "Etiquetas", "Saldo inicial", "Activo",
]  # fmt: skip

COLUMNS = {
    "legal_name": {"razon social", "nombre", "proveedor"},
    "trade_name": {"nombre de fantasia", "fantasia"},
    "tax_id_type": {"tipo de documento", "tipo documento", "tipo doc"},
    "tax_id": {"documento", "cuit", "nro de documento", "numero de documento", "cuit/dni", "nro doc"},
    "vat_condition": {"condicion de iva", "condicion iva", "iva"},
    "province": {"provincia"},
    "city": {"localidad", "ciudad"},
    "street": {"domicilio", "direccion"},
    "due_days": {"plazo de pago", "plazo", "plazo de vencimiento", "dias"},
    "email": {"email", "mail", "correo"},
    "phone": {"telefono", "tel"},
    "internal_code": {"codigo"},
    "tags": {"etiquetas", "tags"},
    "opening_balance": {"saldo inicial", "saldo"},
    "is_active": {"activo"},
}
VAT_WORDS = {
    "ri": "RI", "responsable inscripto": "RI", "inscripto": "RI",
    "monotributo": "MONOTRIBUTO", "mt": "MONOTRIBUTO", "monotributista": "MONOTRIBUTO", "mo": "MONOTRIBUTO",
    "exento": "EXENTO", "ex": "EXENTO", "iva exento": "EXENTO",
    "na": "NA", "no alcanzado": "NA", "iva no alcanzado": "NA",
}  # fmt: skip
VALID_DAYS = {d for d, _ in DUE_DAYS_CHOICES}


class SupplierImportError(Exception):
    """El archivo no se puede leer."""


def _norm(text) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", text).strip()


def decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise SupplierImportError("No pudimos leer el archivo: guardalo como CSV (UTF-8).")


@dataclass
class Row:
    number: int
    data: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _decimal(text: str) -> Decimal:
    """Formato argentino (1.234,56 · 1.500 = mil quinientos) y acotado; ValueError si no sirve."""
    try:
        value = parse_ar(text)
    except Exception:
        raise ValueError from None
    if to_decimal(value, allow_negative=True) is None:
        raise ValueError
    return value


def parse(csv_text: str) -> list[Row]:
    try:
        return _parse(csv_text)
    except csv.Error as exc:
        raise SupplierImportError(f"El CSV está mal formado ({exc}). Revisá el archivo y volvé a subirlo.") from None


def _parse(csv_text: str) -> list[Row]:
    if not csv_text.strip():
        raise SupplierImportError("El archivo está vacío.")
    sample = csv_text[:2000]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.reader(io.StringIO(csv_text), delimiter=delimiter)
    try:
        header = next(reader)
    except StopIteration:
        raise SupplierImportError("El archivo está vacío.") from None
    index: dict[str, int] = {}
    for pos, name in enumerate(header):
        key = _norm(name)
        for target, words in COLUMNS.items():
            if key in words and target not in index:
                index[target] = pos
    for needed, label in (("legal_name", "Razón social"), ("tax_id", "Documento (o CUIT)")):
        if needed not in index:
            raise SupplierImportError(f"Falta la columna «{label}» en la primera fila.")
    rows: list[Row] = []
    seen: set[tuple[str, str]] = set()
    for n, raw in enumerate(reader, start=2):
        if not any(c.strip() for c in raw):
            continue
        if len(rows) >= MAX_ROWS:
            raise SupplierImportError(f"El archivo tiene más de {MAX_ROWS} filas: dividilo en partes.")
        row = Row(number=n)

        def cell(key, raw=raw):
            pos = index.get(key)
            return raw[pos].strip() if pos is not None and pos < len(raw) else ""

        legal = cell("legal_name")
        if not legal:
            row.errors.append("Falta la razón social.")
        kind = cell("tax_id_type").upper() or "CUIT"
        if kind not in Supplier.TaxIdType.values:
            row.errors.append("El tipo de documento es CUIT o DNI.")
            kind = "CUIT"
        number = re.sub(r"\D", "", cell("tax_id"))
        if not number:
            row.errors.append("Falta el documento.")
        elif kind == "CUIT":
            try:
                number = validate_cuit(number)
            except Exception as exc:
                row.errors.append("; ".join(getattr(exc, "messages", [str(exc)])))
        elif not 7 <= len(number) <= 8:
            row.errors.append("El DNI tiene 7 u 8 dígitos.")
        vat_text = cell("vat_condition")
        vat = VAT_WORDS.get(_norm(vat_text), "") if vat_text else "RI"
        if not vat:
            row.errors.append(
                f"La condición de IVA «{vat_text}» no es válida (RI, Monotributo, Exento, No alcanzado)."
            )
        if kind == "DNI" and vat == "RI":
            row.errors.append("Un responsable inscripto se identifica con CUIT.")
        province = cell("province")
        if province:
            match = next((p for p in PROVINCES if _norm(p) == _norm(province)), None)
            if match is None:
                row.errors.append(f"La provincia «{province}» no es una de las 24 jurisdicciones.")
            province = match or ""
        due = None
        if cell("due_days"):
            try:
                due = int(cell("due_days").split()[0])
                if due not in VALID_DAYS:
                    raise ValueError
            except ValueError:
                row.errors.append("El plazo de pago es 1, 7, 10, 15, 20, 30, 45, 60 o 90 días.")
        balance = Decimal(0)
        if cell("opening_balance"):
            try:
                balance = _decimal(cell("opening_balance"))
            except ValueError:
                row.errors.append(f"El saldo inicial «{cell('opening_balance')}» no es un número.")
        email = cell("email")
        if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            row.errors.append(f"El email «{email}» no parece válido.")
        key = (kind, number)
        if number and key in seen:
            row.errors.append("Ese documento está repetido en el archivo.")
        seen.add(key)
        if number and Supplier.objects.filter(tax_id_type=kind, tax_id=number).exists():
            row.errors.append("Ya existe un proveedor con ese documento.")
        active_text = _norm(cell("is_active"))
        row.data = {
            "legal_name": legal[:128], "trade_name": cell("trade_name")[:128], "tax_id_type": kind,
            "tax_id": number, "vat_condition": vat or "RI", "province": province, "city": cell("city")[:100],
            "street": cell("street")[:100], "due_days": due, "email": email, "phone": cell("phone")[:50],
            "internal_code": cell("internal_code")[:50],
            "tags": [t.strip() for t in re.split(r"[|/]", cell("tags")) if t.strip()],
            "opening_balance": balance, "is_active": active_text not in ("no", "0", "false", "n"),
        }  # fmt: skip
        rows.append(row)
    if not rows:
        raise SupplierImportError("El archivo no tiene filas para importar.")
    return rows


@transaction.atomic
def import_rows(rows: list[Row], *, user, request=None) -> int:
    """Crea todos los proveedores o ninguno."""
    bad = [r for r in rows if not r.ok]
    if bad:
        raise SupplierImportError(f"Hay {len(bad)} fila(s) con error: no se importó nada.")
    Supplier.objects.bulk_create(Supplier(**r.data) for r in rows)
    audit.record(
        user, "purchasing.suppliers_imported", None, request=request, after={"proveedores": len(rows)}
    )
    return len(rows)


def export_rows(queryset):
    yield HEADER
    for s in queryset:
        yield [
            csv_cell(v) for v in (
                s.legal_name, s.trade_name, s.tax_id_type, s.tax_id, s.get_vat_condition_display(), s.province,
                s.city, s.street, s.due_days or "", s.email, s.phone, s.internal_code, "|".join(s.tags or []),
                str(s.opening_balance).replace(".", ","), "Sí" if s.is_active else "No",
            )
        ]  # fmt: skip
