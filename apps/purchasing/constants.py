"""Tipos de comprobante de compra y reglas de qué se ofrece según las condiciones de IVA (doc 04, §5.1 y §5.2)."""

from decimal import Decimal

# Alícuotas de IVA que admite una compra (Contabilium 3.4).
VAT_RATES = [Decimal("0"), Decimal("2.5"), Decimal("5"), Decimal("10.5"), Decimal("21"), Decimal("27")]
TAXED_RATES = [r for r in VAT_RATES if r > 0]

# Jurisdicciones de IIBB (las 24 de Convenio Multilateral).
PROVINCES = [
    "Buenos Aires",
    "Ciudad Autónoma de Buenos Aires",
    "Catamarca",
    "Chaco",
    "Chubut",
    "Córdoba",
    "Corrientes",
    "Entre Ríos",
    "Formosa",
    "Jujuy",
    "La Pampa",
    "La Rioja",
    "Mendoza",
    "Misiones",
    "Neuquén",
    "Río Negro",
    "Salta",
    "San Juan",
    "San Luis",
    "Santa Cruz",
    "Santa Fe",
    "Santiago del Estero",
    "Tierra del Fuego",
    "Tucumán",
]

# (código, nombre, clase) — clase: factura, nc o nd. Letra: A, B, C, E, X (otro).
DOC_TYPES = [
    ("FCA", "Factura A", "factura"),
    ("NCA", "Nota de crédito A", "nc"),
    ("NDA", "Nota de débito A", "nd"),
    ("FCB", "Factura B", "factura"),
    ("NCB", "Nota de crédito B", "nc"),
    ("NDB", "Nota de débito B", "nd"),
    ("FCC", "Factura C", "factura"),
    ("NCC", "Nota de crédito C", "nc"),
    ("NDC", "Nota de débito C", "nd"),
    ("FCE", "Factura E", "factura"),
    ("NCE", "Nota de crédito E", "nc"),
    ("NDE", "Nota de débito E", "nd"),
    ("OTR", "Otro comprobante", "factura"),
]
DOC_TYPE_CHOICES = [(code, name) for code, name, _ in DOC_TYPES]
DOC_LABELS = {code: name for code, name, _ in DOC_TYPES}
DOC_CLASS = {code: kind for code, _, kind in DOC_TYPES}
DOC_SHORT = {
    "FCA": "FC A", "NCA": "NC A", "NDA": "ND A", "FCB": "FC B", "NCB": "NC B", "NDB": "ND B",
    "FCC": "FC C", "NCC": "NC C", "NDC": "ND C", "FCE": "FC E", "NCE": "NC E", "NDE": "ND E", "OTR": "Otro",
}  # fmt: skip

# Los que discriminan IVA cuando Deutsch es responsable inscripto (5.2): A y «Otro».
DISCRIMINATING = {"FCA", "NCA", "NDA", "OTR"}

RUBROS = [
    ("goods", "Bienes"),
    ("fixed_assets", "Bienes de uso"),
    ("leases", "Locaciones"),
    ("services", "Servicios"),
]

DUE_DAYS_CHOICES = [(d, f"{d} días" if d != 1 else "1 día") for d in (1, 7, 10, 15, 20, 30, 45, 60, 90)]


def is_credit_note(code: str) -> bool:
    return DOC_CLASS.get(code) == "nc"


def sign(code: str) -> int:
    """Una nota de crédito resta en la cuenta corriente del proveedor; lo demás suma."""
    return -1 if is_credit_note(code) else 1


def allowed_types(company_vat: str, supplier_vat: str) -> list[str]:
    """Códigos que se ofrecen según la condición de IVA de Deutsch y la del proveedor (doc 04, §5.1).

    Decisión: si el proveedor es monotributista se ofrecen solo los C (y no «Otro»), como pide el ticket.
    """
    c_types = ["FCC", "NCC", "NDC"]
    if supplier_vat in ("MONOTRIBUTO", "EXENTO"):
        return c_types
    a_b = ["FCA", "NCA", "NDA", "FCB", "NCB", "NDB"]
    if company_vat == "RI":
        return [*a_b, "FCE", "NCE", "NDE", "OTR"]
    return [*a_b, "OTR"]


def discriminates_vat(company_vat: str, code: str) -> bool:
    return company_vat == "RI" and code in DISCRIMINATING
