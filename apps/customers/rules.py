"""Reglas de la ficha fiscal del cliente (doc 02, 3.7)."""

import re


def digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def check_document(*, vat_condition, tax_id_type, personeria, tax_id) -> str | None:
    """Devuelve el motivo por el que la combinación no vale, o None si está bien.

    Responsable inscripto e IVA no alcanzado solo con CUIT; consumidor final admite DNI o CUIT; la persona
    jurídica solo con CUIT. Un CUIT tiene 11 dígitos.
    """
    from .models import Customer

    cuit_only = vat_condition in (Customer.VatCondition.RI, Customer.VatCondition.NO_ALCANZADO)
    if cuit_only and tax_id_type != Customer.TaxIdType.CUIT:
        return "Un cliente Responsable inscripto o con IVA no alcanzado se identifica solo con CUIT."
    if personeria == Customer.Personeria.JURIDICA and tax_id_type != Customer.TaxIdType.CUIT:
        return "Una persona jurídica se identifica solo con CUIT."
    if tax_id_type == Customer.TaxIdType.CUIT and tax_id and len(digits(tax_id)) != 11:
        return "El CUIT tiene 11 dígitos."
    if tax_id_type == Customer.TaxIdType.CUIT and cuit_only and not tax_id:
        return "Falta el CUIT."
    return None
