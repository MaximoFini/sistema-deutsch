"""Asignación y búsqueda de códigos de etiqueta."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.catalog.models import Variant

from .models import VariantCode


def format_code(pk: int) -> str:
    return f"{settings.LABEL_CODE_PREFIX}{pk:06d}"


def normalize(raw: str) -> str:
    """Lo que escribe un lector o una persona: sin espacios y en mayúsculas."""
    return raw.strip().upper() if isinstance(raw, str) else ""


@transaction.atomic
def assign_code(variant: Variant) -> tuple[VariantCode, bool]:
    """Devuelve (código, creado). Si la variante ya tiene código no cambia nada."""
    existing = VariantCode.objects.filter(variant=variant).first()
    if existing:
        return existing, False
    try:
        with transaction.atomic():
            row = VariantCode.objects.create(variant=variant, code=f"TMP-{uuid.uuid4().hex[:12]}")
            row.code = format_code(row.pk)
            row.save(update_fields=["code", "updated_at"])
    except IntegrityError:
        # Otro proceso le asignó el código a la misma variante en el mismo momento.
        existing = VariantCode.objects.filter(variant=variant).first()
        if existing:
            return existing, False
        raise
    return row, True


def assign_missing() -> tuple[int, int]:
    """Código para toda variante activa sin él. Devuelve (generados, ya existían)."""
    have = VariantCode.objects.count()
    created = 0
    for variant in Variant.objects.filter(is_active=True, label_code__isnull=True).order_by("pk").iterator():
        _, was_created = assign_code(variant)
        created += was_created
    return created, have


def find(raw: str) -> VariantCode | None:
    code = normalize(raw)
    if not code:
        return None
    return VariantCode.objects.select_related("variant__product").filter(code=code).first()
