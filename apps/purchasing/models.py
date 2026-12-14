"""Compras y proveedores (RC-09, DDEV-107): proveedores, comprobantes de compra con importes por alícuota y
percepciones, líneas con productos (suben stock y costo) y órdenes de compra.

Los proveedores NO son clientes (`customers.Customer` queda aparte). Este módulo no tiene claves foráneas a ventas,
mayorista ni contabilidad: el asiento sale por `apps.accounting.services.post_event` y el stock por
`apps.inventory.services.receive_purchase`. El costo del producto lo escribe `apps.pricing.services`.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.catalog.models import Variant
from apps.core.models import CURRENCY_CHOICES, TimeStampedModel, money_field, quantity_field
from apps.inventory.models import Warehouse
from apps.wholesale.storage import private_storage

from .constants import DOC_CLASS, DOC_LABELS, DOC_SHORT, DOC_TYPE_CHOICES, DUE_DAYS_CHOICES, RUBROS


def today():
    return timezone.localdate()


class Supplier(TimeStampedModel):
    class TaxIdType(models.TextChoices):
        CUIT = "CUIT", "CUIT"
        DNI = "DNI", "DNI"

    class VatCondition(models.TextChoices):
        RI = "RI", "Responsable inscripto"
        MONOTRIBUTO = "MONOTRIBUTO", "Monotributo"
        EXENTO = "EXENTO", "Exento"
        NO_ALCANZADO = "NA", "IVA no alcanzado"

    class Personeria(models.TextChoices):
        FISICA = "F", "Persona humana"
        JURIDICA = "J", "Persona jurídica"

    legal_name = models.CharField("razón social", max_length=128)
    trade_name = models.CharField("nombre de fantasía", max_length=128, blank=True)
    internal_code = models.CharField("código", max_length=50, blank=True, db_index=True)
    tax_id_type = models.CharField(
        "tipo de documento", max_length=4, choices=TaxIdType.choices, default="CUIT"
    )
    tax_id = models.CharField("número de documento", max_length=13, db_index=True)
    vat_condition = models.CharField(
        "condición de IVA", max_length=12, choices=VatCondition.choices, default=VatCondition.RI
    )
    personeria = models.CharField("personería", max_length=1, choices=Personeria.choices, blank=True)
    email = models.EmailField("email", blank=True)
    phone = models.CharField("teléfono", max_length=50, blank=True)
    street = models.CharField("domicilio", max_length=100, blank=True)
    city = models.CharField("localidad", max_length=100, blank=True)
    province = models.CharField("provincia", max_length=60, blank=True)
    postal_code = models.CharField("código postal", max_length=10, blank=True)
    due_days = models.PositiveSmallIntegerField(
        "plazo de pago (días)", null=True, blank=True, choices=DUE_DAYS_CHOICES
    )
    tags = models.JSONField("etiquetas", default=list, blank=True)
    opening_balance = money_field(
        "saldo inicial",
        help_text="Lo que Deutsch le debe al proveedor al arrancar. Negativo si el proveedor nos debe a nosotros.",
    )
    notes = models.TextField("notas", blank=True)
    is_active = models.BooleanField("activo", default=True)

    class Meta:
        verbose_name = "proveedor"
        verbose_name_plural = "proveedores"
        ordering = ["legal_name"]
        permissions = [("import_suppliers", "Puede importar proveedores desde un archivo")]
        constraints = [
            models.UniqueConstraint(
                fields=["tax_id_type", "tax_id"],
                condition=~models.Q(tax_id=""),
                name="unique_supplier_document",
            )
        ]

    def __str__(self) -> str:
        return self.trade_name or self.legal_name


class PurchaseCategory(models.Model):
    name = models.CharField("nombre", max_length=100, unique=True)
    is_active = models.BooleanField("activa", default=True)

    class Meta:
        verbose_name = "categoría de compra"
        verbose_name_plural = "categorías de compra"
        ordering = ["name"]
        permissions = [("manage_purchase_categories", "Puede administrar las categorías de compra")]

    def __str__(self) -> str:
        return self.name


class PurchaseOrder(TimeStampedModel):
    """Orden de compra: un pedido al proveedor. No mueve stock ni cuenta corriente (doc 04, §5.7)."""

    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="orders")
    number = models.PositiveIntegerField("número", unique=True)
    area = models.CharField("área", max_length=50)
    requester = models.CharField("solicitante", max_length=128, blank=True)
    date = models.DateField("fecha", default=today)
    delivery_date = models.DateField("fecha de entrega", null=True, blank=True)
    currency = models.CharField("moneda", max_length=3, choices=CURRENCY_CHOICES, default="ARS")
    exchange_rate = models.DecimalField("tipo de cambio", max_digits=14, decimal_places=4, default=1)
    notes = models.TextField("observaciones", blank=True)
    cancelled_at = models.DateTimeField("cancelada", null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "orden de compra"
        verbose_name_plural = "órdenes de compra"
        ordering = ["-number"]

    def __str__(self) -> str:
        return f"OC {self.number:06d}"


class PurchaseOrderLine(models.Model):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    variant = models.ForeignKey(Variant, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    description = models.CharField("descripción", max_length=500)
    quantity = quantity_field("cantidad")
    unit_cost = money_field("costo s/IVA")
    bonus_pct = models.DecimalField("bonificación %", max_digits=5, decimal_places=2, default=0)
    vat_rate = models.DecimalField("IVA %", max_digits=5, decimal_places=2, default=21)

    class Meta:
        ordering = ["id"]

    @property
    def net(self) -> Decimal:
        from .calc import line_net

        return line_net(self.quantity, self.unit_cost, self.bonus_pct)

    @property
    def vat(self) -> Decimal:
        from .calc import line_vat

        return line_vat(self.net, self.vat_rate)


class Purchase(TimeStampedModel):
    """Comprobante de compra. Se carga a mano: no se emite, no pasa por ARCA."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Vigente"
        VOIDED = "voided", "Anulada"

    class DiscountMode(models.TextChoices):
        ACCUMULATE = "accumulate", "Acumulable (D1 + D2 + D3)"
        CASCADE = "cascade", "En cascada"

    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchases")
    doc_type = models.CharField("tipo", max_length=3, choices=DOC_TYPE_CHOICES)
    number = models.CharField("número", max_length=13)
    order = models.ForeignKey(
        PurchaseOrder, null=True, blank=True, on_delete=models.PROTECT, related_name="purchases"
    )
    issued_on = models.DateField("fecha de emisión", default=today)
    accounting_date = models.DateField("fecha contable", default=today)
    due_1 = models.DateField("primer vencimiento", null=True, blank=True)
    due_2 = models.DateField("segundo vencimiento", null=True, blank=True)
    currency = models.CharField("moneda", max_length=3, choices=CURRENCY_CHOICES, default="ARS")
    exchange_rate = models.DecimalField("tipo de cambio", max_digits=14, decimal_places=4, default=1)
    # Importes (en la moneda del comprobante)
    taxed_2_5 = money_field("gravado 2,5 %")
    taxed_5 = money_field("gravado 5 %")
    taxed_10_5 = money_field("gravado 10,5 %")
    taxed_21 = money_field("gravado 21 %")
    taxed_27 = money_field("gravado 27 %")
    untaxed = money_field("no gravado")
    exempt = money_field("exento")
    undiscriminated = money_field("importe (sin discriminar IVA)")
    global_discount = money_field("descuento global")
    vat_amount = money_field("IVA")
    vat_perception = money_field("percepción de IVA")
    rg5329 = money_field("percepción IVA RG 5329/2023")
    national_tax = money_field("impuestos nacionales")
    municipal_tax = money_field("impuestos municipales")
    internal_tax = money_field("impuestos internos")
    other_tax = money_field("otros impuestos")
    iibb_total = money_field("percepciones de IIBB")
    # Derivados, guardados para listar y exportar sin recalcular
    amounts_total = money_field("importes")
    taxes_total = money_field("impuestos")
    total = money_field("total")
    rubro = models.CharField("rubro", max_length=14, choices=RUBROS, blank=True)
    category = models.ForeignKey(PurchaseCategory, null=True, blank=True, on_delete=models.SET_NULL)
    attachment = models.FileField(
        "foto o PDF del comprobante", storage=private_storage, upload_to="compras/%Y/%m/", blank=True
    )
    attachment_name = models.CharField(max_length=200, blank=True, editable=False)
    notes = models.TextField("observaciones", blank=True)
    # Con productos
    warehouse = models.ForeignKey(
        Warehouse, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    discount_mode = models.CharField(
        "descuentos", max_length=10, choices=DiscountMode.choices, default=DiscountMode.ACCUMULATE
    )
    effects_applied = models.BooleanField(
        "tiene efectos",
        default=False,
        help_text="Movió stock o costo, o publicó un asiento: ya no se edita ni se borra, se anula.",
    )
    status = models.CharField("estado", max_length=10, choices=Status.choices, default=Status.ACTIVE)
    voided_at = models.DateTimeField("anulada", null=True, blank=True)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    void_reason = models.CharField("motivo de la anulación", max_length=300, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "compra"
        verbose_name_plural = "compras"
        ordering = ["-accounting_date", "-id"]
        permissions = [("void_purchase", "Puede anular y borrar compras")]
        constraints = [
            models.UniqueConstraint(fields=["supplier", "doc_type", "number"], name="unique_purchase_number"),
            models.CheckConstraint(
                condition=models.Q(exchange_rate__gt=0), name="purchase_exchange_rate_gt0"
            ),
        ]
        indexes = [models.Index(fields=["accounting_date"], name="purchase_acc_date_idx")]

    def __str__(self) -> str:
        return f"{self.short_label} {self.number}"

    @property
    def label(self) -> str:
        return DOC_LABELS.get(self.doc_type, self.doc_type)

    @property
    def short_label(self) -> str:
        return DOC_SHORT.get(self.doc_type, self.doc_type)

    @property
    def is_credit_note(self) -> bool:
        return DOC_CLASS.get(self.doc_type) == "nc"

    @property
    def taxed_total(self) -> Decimal:
        return self.taxed_2_5 + self.taxed_5 + self.taxed_10_5 + self.taxed_21 + self.taxed_27

    @property
    def perceptions_total(self) -> Decimal:
        return self.vat_perception + self.iibb_total + self.rg5329

    @property
    def total_ars(self) -> Decimal:
        return (self.total * self.exchange_rate).quantize(Decimal("0.01"))

    @property
    def is_voided(self) -> bool:
        return self.status == self.Status.VOIDED

    @property
    def source_key(self) -> str:
        return f"purchase:{self.pk}"


class PurchaseIibb(models.Model):
    """Percepción de IIBB de una compra, por jurisdicción: una sola fila por jurisdicción, importe > 0."""

    purchase = models.ForeignKey(Purchase, on_delete=models.CASCADE, related_name="iibb")
    jurisdiction = models.CharField("jurisdicción", max_length=60)
    amount = money_field("importe")

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["purchase", "jurisdiction"], name="unique_purchase_iibb"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="purchase_iibb_amount_gt0"),
        ]


class PurchaseLine(models.Model):
    purchase = models.ForeignKey(Purchase, on_delete=models.CASCADE, related_name="lines")
    variant = models.ForeignKey(Variant, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    order_line = models.ForeignKey(
        PurchaseOrderLine, null=True, blank=True, on_delete=models.SET_NULL, related_name="received_lines"
    )
    description = models.CharField("descripción", max_length=500)
    quantity = quantity_field("cantidad")
    unit_cost = money_field("costo s/IVA")
    bonus_pct = models.DecimalField("bonificación %", max_digits=5, decimal_places=2, default=0)
    discount_1 = models.DecimalField("D1 %", max_digits=5, decimal_places=2, default=0)
    discount_2 = models.DecimalField("D2 %", max_digits=5, decimal_places=2, default=0)
    discount_3 = models.DecimalField("D3 %", max_digits=5, decimal_places=2, default=0)
    vat_rate = models.DecimalField("IVA %", max_digits=5, decimal_places=2, default=21)
    net = money_field("subtotal s/IVA")
    vat = money_field("IVA")

    class Meta:
        ordering = ["id"]
