"""Reglas de negocio de las etiquetas: filtros, impresión y verificación."""

from __future__ import annotations

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.audit import services as audit
from apps.catalog.models import Variant

from . import pdf
from .models import LabelPrintLog, LabelSize, VariantCode

PDF_LIMIT = 2000
STATES = {"pending": "Sin imprimir", "printed": "Impresa", "verified": "Verificada"}


def active_codes():
    return VariantCode.objects.filter(variant__is_active=True).select_related("variant__product")


def filter_codes(qs, q="", categoria="", estado="", pendientes=False):
    q = (q or "").strip()
    if q:
        qs = qs.filter(
            Q(code__icontains=q) | Q(variant__sku__icontains=q) | Q(variant__product__name__icontains=q)
        )
    if categoria:
        qs = qs.filter(variant__product__category=categoria)
    if estado == "pending":
        qs = qs.filter(printed_at__isnull=True)
    elif estado == "printed":
        qs = qs.filter(printed_at__isnull=False, verified_at__isnull=True)
    elif estado == "verified":
        qs = qs.filter(verified_at__isnull=False)
    if pendientes:
        qs = qs.filter(verified_at__isnull=True)
    return qs.order_by("variant__product__category", "variant__product__name", "variant__sku")


def progress() -> dict:
    qs = active_codes()
    total = qs.count()
    verified = qs.filter(verified_at__isnull=False).count()
    printed = qs.filter(printed_at__isnull=False).count()
    missing = Variant.objects.filter(is_active=True, label_code__isnull=True).count()
    return {"total": total, "verified": verified, "printed": printed, "missing": missing}


def attribute_text(variant) -> str:
    return pdf.attribute_line(variant.attributes)


@transaction.atomic
def print_labels(rows: list[VariantCode], size: LabelSize, user, request=None, reason: str = "") -> bytes:
    """Genera el PDF y deja registrado qué se imprimió, quién y cuándo."""
    content = pdf.build_labels_pdf(rows, size)
    now = timezone.now()
    ids = [r.pk for r in rows]
    VariantCode.objects.filter(pk__in=ids, printed_at__isnull=True).update(printed_at=now, printed_by=user)
    VariantCode.objects.filter(pk__in=ids).update(print_count=F("print_count") + 1)
    LabelPrintLog.objects.bulk_create(
        [LabelPrintLog(variant_code=r, user=user, size=size, reason=reason[:120]) for r in rows]
    )
    audit.record(
        user, "labeling.labels_printed", request=request, cantidad=len(rows), tamano=size.name, motivo=reason
    )
    return content


def verify(row: VariantCode, user, request=None) -> bool:
    """Marca la etiqueta como verificada la primera vez. Devuelve True si recién se marcó."""
    with transaction.atomic():
        locked = VariantCode.objects.select_for_update().get(pk=row.pk)
        if locked.verified_at:
            return False
        locked.verified_at = timezone.now()
        locked.verified_by = user
        locked.save(update_fields=["verified_at", "verified_by", "updated_at"])
        audit.record(user, "labeling.variant_verified", locked, request=request, sku=locked.variant.sku)
    row.verified_at, row.verified_by = locked.verified_at, user
    return True
