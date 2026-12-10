from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.catalog.models import Variant
from apps.core.models import CURRENCY_CHOICES, TimeStampedModel, money_field


class PriceList(TimeStampedModel):
    code = models.CharField("código", max_length=30, unique=True)  # MINORISTA, MAYORISTA
    name = models.CharField("nombre", max_length=100)
    currency = models.CharField("moneda", max_length=3, choices=CURRENCY_CHOICES, default="ARS")
    prices_include_vat = models.BooleanField("precios con IVA incluido", default=True)
    is_active = models.BooleanField("activa", default=True)
    # Lista automática (RC-03): precio = precio de la lista base × (1 + porcentaje / 100).
    base_list = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="automatic_lists",
        verbose_name="lista base",
    )
    auto_pct = models.DecimalField(
        "porcentaje sobre la base",
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Negativo para descontar: -30 deja el 70 % del precio base.",
    )

    class Meta:
        verbose_name = "lista de precios"
        verbose_name_plural = "listas de precios"

    @property
    def is_automatic(self) -> bool:
        return self.base_list_id is not None and self.auto_pct is not None

    def __str__(self) -> str:
        return self.name


class PriceListItem(TimeStampedModel):
    """Precio con vigencia: nunca se pisa, se agrega una fila nueva (historial)."""

    price_list = models.ForeignKey(PriceList, on_delete=models.PROTECT, related_name="items")
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT, related_name="prices")
    price = money_field("precio")
    promotional_price = money_field("precio promocional", null=True, blank=True, default=None)
    vat_rate = models.DecimalField("alícuota IVA %", max_digits=5, decimal_places=2, default=21)
    valid_from = models.DateTimeField("vigente desde", default=timezone.now)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="cambiado por",
    )
    reason = models.CharField("motivo", max_length=120, blank=True)

    class Meta:
        verbose_name = "precio"
        verbose_name_plural = "precios"
        constraints = [
            models.UniqueConstraint(
                fields=["price_list", "variant", "valid_from"], name="unique_price_validity"
            )
        ]
        indexes = [models.Index(fields=["price_list", "variant", "-valid_from"])]


class VariantCost(TimeStampedModel):
    """Costo interno sin IVA de una variante, con historial: nunca se pisa, se agrega una fila (RC-03)."""

    class Source(models.TextChoices):
        MANUAL = "manual", "Carga manual"
        MASS_UPDATE = "mass_update", "Aumento masivo"
        PURCHASE = "purchase", "Compra (promedio ponderado)"
        IMPORT = "import", "Importación"

    variant = models.ForeignKey(Variant, on_delete=models.PROTECT, related_name="costs")
    cost = money_field("costo (sin IVA)")
    valid_from = models.DateTimeField("vigente desde", default=timezone.now)
    source = models.CharField("origen", max_length=12, choices=Source.choices, default=Source.MANUAL)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    note = models.CharField("nota", max_length=200, blank=True)

    class Meta:
        verbose_name = "costo"
        verbose_name_plural = "costos"
        ordering = ["-valid_from", "-id"]
        indexes = [models.Index(fields=["variant", "-valid_from"])]
        permissions = [
            ("view_cost", "Puede ver el costo y la rentabilidad"),
            ("change_pricing", "Puede cambiar costos, rentabilidad y listas de precios"),
            ("mass_update_prices", "Puede hacer aumentos masivos de precios y costos"),
        ]


class VariantPricing(TimeStampedModel):
    """Rentabilidad y alícuota de IVA de una variante, para calcular el precio por costo (RC-03)."""

    variant = models.OneToOneField(Variant, on_delete=models.CASCADE, related_name="pricing")
    margin_pct = models.DecimalField(
        "rentabilidad %",
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Vacía = el precio se carga a mano.",
    )
    vat_rate = models.DecimalField("alícuota IVA %", max_digits=5, decimal_places=2, default=21)

    class Meta:
        verbose_name = "rentabilidad"
        verbose_name_plural = "rentabilidades"
