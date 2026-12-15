"""Etiquetas QR: un código propio e inmutable por variante, y el registro de su etiquetado.

El código vive en su propia tabla (no en `Variant.barcode`): los importadores de Tiendanube y
Contabilium escriben `barcode` con el código externo, y este código interno nunca debe viajar a un
canal como GTIN.
"""

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class VariantCode(TimeStampedModel):
    """Código interno de una variante (el contenido del QR). Nunca se borra ni se reutiliza."""

    variant = models.OneToOneField(
        "catalog.Variant", on_delete=models.PROTECT, related_name="label_code", verbose_name="variante"
    )
    code = models.CharField("código", max_length=16, unique=True)
    printed_at = models.DateTimeField("primera impresión", null=True, blank=True)
    printed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="impresa por",
    )
    print_count = models.PositiveIntegerField("veces impresa", default=0)
    verified_at = models.DateTimeField("verificada", null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="verificada por",
    )

    class Meta:
        verbose_name = "código de etiqueta"
        verbose_name_plural = "códigos de etiqueta"
        ordering = ["code"]
        permissions = [
            ("manage_codes", "Puede generar códigos de etiqueta y configurar las etiquetas"),
            ("operate_labels", "Puede imprimir, escanear y verificar etiquetas"),
        ]

    def __str__(self) -> str:
        return self.code

    @property
    def state(self) -> str:
        if self.verified_at:
            return "verified"
        return "printed" if self.printed_at else "pending"


class LabelSize(TimeStampedModel):
    name = models.CharField("nombre", max_length=40)
    width_mm = models.PositiveSmallIntegerField("ancho (mm)")
    height_mm = models.PositiveSmallIntegerField("alto (mm)")
    is_default = models.BooleanField("por defecto", default=False)

    class Meta:
        verbose_name = "tamaño de etiqueta"
        verbose_name_plural = "tamaños de etiqueta"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"], condition=models.Q(is_default=True), name="unique_default_label_size"
            )
        ]

    def __str__(self) -> str:
        return self.name


class PlacementRule(TimeStampedModel):
    """Dónde del envase va la etiqueta, por categoría (texto de la franja «Pegar en»)."""

    category = models.CharField("categoría", max_length=150, unique=True)
    text = models.CharField("lugar", max_length=60)

    class Meta:
        verbose_name = "lugar de la etiqueta"
        verbose_name_plural = "lugares de la etiqueta"
        ordering = ["category"]

    def __str__(self) -> str:
        return f"{self.category}: {self.text}"


class LabelPrintLog(models.Model):
    variant_code = models.ForeignKey(VariantCode, on_delete=models.PROTECT, related_name="prints")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    printed_at = models.DateTimeField(auto_now_add=True)
    size = models.ForeignKey(LabelSize, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField("motivo", max_length=120, blank=True)

    class Meta:
        verbose_name = "impresión de etiqueta"
        verbose_name_plural = "impresiones de etiqueta"
        ordering = ["-printed_at"]
