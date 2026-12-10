"""Consulta al padrón de ARCA para completar la ficha del cliente (RC-03).

Necesita el certificado de ARCA, que todavía no hay (ver RC-05). Hasta entonces la consulta responde que no
está disponible y la ficha se completa a mano. Cuando haya certificado, se apunta `ARCA_PADRON_BACKEND` a una
función `(cuit) -> dict | None` con las claves `legal_name`, `trade_name`, `vat_condition`, `street`, `city`,
`province` y `postal_code`; devolver None significa que el CUIT no existe en el padrón.
"""

from dataclasses import dataclass, field

from django.conf import settings
from django.utils.module_loading import import_string

NOT_FOUND = "No se encontraron datos en ARCA para ese CUIT. Completá la ficha a mano."
UNAVAILABLE = (
    "La consulta a ARCA todavía no está disponible (falta el certificado). Completá la ficha a mano."
)


@dataclass
class PadronResult:
    found: bool
    message: str = ""
    data: dict = field(default_factory=dict)


def lookup(cuit: str) -> PadronResult:
    from .rules import digits

    cuit = digits(cuit)
    if len(cuit) != 11:
        return PadronResult(False, "Escribí un CUIT de 11 dígitos para consultar.")
    path = getattr(settings, "ARCA_PADRON_BACKEND", "")
    if not path:
        return PadronResult(False, UNAVAILABLE)
    try:
        data = import_string(path)(cuit)
    except Exception:  # un corte de ARCA no puede romper la ficha
        return PadronResult(False, "ARCA no respondió. Probá de nuevo en un rato o completá a mano.")
    if not data:
        return PadronResult(False, NOT_FOUND)
    return PadronResult(
        True, "Completamos los datos con el padrón de ARCA. Revisalos antes de guardar.", data
    )
