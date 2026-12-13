from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models

from apps.core.models import CURRENCY_CHOICES, TimeStampedModel, money_field, quantity_field


class SalesDocument(TimeStampedModel):
    """Documento de venta genérico (principio ERP n.º 4): pedidos, devoluciones y, a futuro,
    facturas y notas de crédito/débito. Nunca una tabla de pedidos por canal."""

    class DocType(models.TextChoices):
        ORDER = "order", "Pedido"
        RETURN = "return", "Devolución"
        INVOICE = "invoice", "Factura"  # futuro (F-02)
        CREDIT_NOTE = "credit_note", "Nota de crédito"  # futuro
        DEBIT_NOTE = "debit_note", "Nota de débito"  # futuro

    doc_type = models.CharField("tipo", max_length=20, choices=DocType.choices, default=DocType.ORDER)
    channel = models.ForeignKey("integrations.Channel", on_delete=models.PROTECT, verbose_name="canal")
    number = models.PositiveIntegerField("número interno", editable=False)
    customer = models.ForeignKey(
        "customers.Customer", null=True, blank=True, on_delete=models.PROTECT, related_name="documents"
    )
    status = models.CharField("estado", max_length=30, default="new", db_index=True)  # ver sales/states.py
    status_before_claim = models.CharField("estado antes del reclamo", max_length=30, blank=True)
    status_changed_at = models.DateTimeField("último cambio de estado", null=True, blank=True)
    channel_reference = models.CharField("referencia del canal", max_length=60, blank=True, db_index=True)
    invoiced_in_contabilium = models.BooleanField("facturado en Contabilium", default=False)
    invoice_number = models.CharField("número de comprobante", max_length=40, blank=True)
    invoiced_at = models.DateTimeField("facturado", null=True, blank=True)
    channel_status = models.CharField("estado en el canal", max_length=60, blank=True)
    issued_at = models.DateTimeField("fecha", db_index=True)
    currency = models.CharField("moneda", max_length=3, choices=CURRENCY_CHOICES, default="ARS")
    subtotal = money_field("subtotal")
    discount_total = money_field("descuentos")
    shipping_total = money_field("envío")
    tax_total = money_field("impuestos")
    total = money_field("total")
    related_document = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="related_documents"
    )
    notes = models.TextField("observaciones", blank=True)
    fiscal = models.JSONField("datos fiscales", null=True, blank=True)  # futuro: PV, tipo cbte, CAE, vto.
    # M7 · reportes: momentos del pedido (los fija `states.change_status`, la primera vez).
    ready_at = models.DateTimeField("listo para preparar", null=True, blank=True, db_index=True)
    dispatched_at = models.DateTimeField("despachado", null=True, blank=True, db_index=True)
    # Venta de ML a la que le falta la comisión o el costo de envío del vendedor (no se puede calcular el neto).
    net_pending = models.BooleanField("neto pendiente", default=False)
    # US-1 (lanzamiento): pedido viejo importado (ML o TiendaQuick), solo lectura. No aparece ni afecta nada
    # operativo (preparación, alertas, stock, emails, canales) pero sí cuenta en los reportes.
    is_historical = models.BooleanField("histórico", default=False, db_index=True)
    # RC-03: vendedor del documento (se propone el asignado al cliente).
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="vendedor",
    )

    class Meta:
        verbose_name = "documento de venta"
        verbose_name_plural = "documentos de venta"
        ordering = ["-issued_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["doc_type", "number"], name="unique_doc_number")]
        indexes = [models.Index(fields=["doc_type", "-issued_at"], name="salesdoc_type_issued_idx")]
        permissions = [
            ("change_order_status", "Puede cambiar el estado interno de un pedido"),
            ("cancel_manual_order", "Puede cancelar pedidos manuales"),
            ("add_manual_order", "Puede cargar y editar pedidos manuales"),
            ("receive_return", "Puede registrar devoluciones"),
            ("mark_return_adjusted", "Puede marcar devoluciones como ajustadas en Contabilium"),
        ]

    def __str__(self) -> str:
        return f"{self.get_doc_type_display()} #{self.number}"

    def save(self, *args, **kwargs):
        if not self.number:
            from .numbering import next_number

            self.number = next_number(self.doc_type)
        super().save(*args, **kwargs)

    def recalculate_totals(self, save=True):
        lines = list(self.lines.all())
        self.subtotal = sum((line.line_total for line in lines), start=0)
        if self.channel.code == "mayorista":
            # M8: precios netos con el IVA aparte (por línea, redondeado al centavo). El descuento es el
            # saldo a favor aplicado.
            self.tax_total = sum(
                (
                    (Decimal(line.line_total) * Decimal(line.vat_rate) / 100).quantize(
                        Decimal("0.01"), ROUND_HALF_UP
                    )
                    for line in lines
                ),
                start=Decimal(0),
            )
            self.total = self.subtotal + self.tax_total - self.discount_total + self.shipping_total
            if save:
                self.save(update_fields=["subtotal", "tax_total", "total", "updated_at"])
            return
        self.total = self.subtotal - self.discount_total + self.shipping_total
        if save:
            self.save(update_fields=["subtotal", "total", "updated_at"])


class SalesLine(models.Model):
    document = models.ForeignKey(SalesDocument, on_delete=models.CASCADE, related_name="lines")
    variant = models.ForeignKey("catalog.Variant", null=True, blank=True, on_delete=models.PROTECT)
    sku_snapshot = models.CharField("SKU", max_length=64)
    description_snapshot = models.CharField("descripción", max_length=300)
    quantity = quantity_field("cantidad")
    unit_price = money_field("precio unitario")
    discount = money_field("descuento")
    vat_rate = models.DecimalField("alícuota IVA %", max_digits=5, decimal_places=2, default=21)
    # RC-03: costo unitario (sin IVA) vigente al momento de la venta; vacío = la variante no tenía costo cargado.
    unit_cost = models.DecimalField("costo unitario", max_digits=14, decimal_places=2, null=True, blank=True)
    line_total = money_field("total línea")
    # M7: comisión del canal para toda la línea (ML: sale_fee × cantidad). Vacía = sin comisión informada.
    channel_fee = models.DecimalField(
        "comisión del canal", max_digits=14, decimal_places=2, null=True, blank=True
    )
    condition = models.CharField(
        "estado de la mercadería",
        max_length=12,
        blank=True,
        default="",
        choices=[("", "—"), ("resellable", "Apto para reventa"), ("damaged", "Dañado")],
    )  # solo en devoluciones

    class Meta:
        verbose_name = "línea"
        verbose_name_plural = "líneas"

    def save(self, *args, **kwargs):
        if self.pk is None and self.unit_cost is None and self.variant_id:
            from apps.pricing.services import current_cost

            cost = current_cost(self.variant)
            self.unit_cost = cost.cost if cost else None
        self.line_total = (
            Decimal(self.quantity) * Decimal(self.unit_price) - Decimal(self.discount)
        ).quantize(Decimal("0.01"))
        super().save(*args, **kwargs)


class Payment(TimeStampedModel):
    class Method(models.TextChoices):
        MERCADOPAGO = "mercadopago", "Mercado Pago"
        TRANSFER = "transfer", "Transferencia"
        CASH = "cash", "Efectivo"
        CURRENT_ACCOUNT = "current_account", "Cuenta corriente"
        BALANCE = "balance", "Saldo a favor"  # M8a: pedido mayorista pagado entero con saldo a favor
        OTHER = "other", "Otro"

    class Status(models.TextChoices):
        PENDING = "pending", "Pendiente"
        CONFIRMED = "confirmed", "Confirmado"
        REJECTED = "rejected", "Rechazado"
        REFUNDED = "refunded", "Devuelto"

    document = models.ForeignKey(SalesDocument, on_delete=models.CASCADE, related_name="payments")
    method = models.CharField("medio", max_length=20, choices=Method.choices)
    amount = money_field("monto")
    status = models.CharField("estado", max_length=12, choices=Status.choices, default=Status.PENDING)
    paid_at = models.DateTimeField("fecha de pago", null=True, blank=True)
    external_reference = models.CharField("referencia externa", max_length=100, blank=True)
    receipt_file = models.FileField("comprobante", upload_to="comprobantes/%Y/%m/", null=True, blank=True)

    class Meta:
        verbose_name = "pago"
        verbose_name_plural = "pagos"


class Shipment(TimeStampedModel):
    class Method(models.TextChoices):
        ME_FLEX = "me_flex", "Mercado Envíos Flex"
        ME_FULL = "me_full", "Mercado Envíos Full"
        ME_COLECTA = "me_colecta", "Mercado Envíos Colecta"
        ME_DROP_OFF = "me_drop_off", "Mercado Envíos punto de entrega / correo"
        ME_CUSTOM = "me_custom", "Mercado Libre: acordar con el vendedor"
        ME_OTHER = "me_other", "Mercado Libre: otra modalidad"
        ENVIO_NUBE = "envio_nube", "Envío Nube"
        PICKUP = "pickup", "Retiro en local"
        CARRIER = "carrier", "Transporte"
        OTHER = "other", "Otro"

    document = models.ForeignKey(SalesDocument, on_delete=models.CASCADE, related_name="shipments")
    external_id = models.CharField("id en el canal", max_length=64, blank=True, db_index=True)
    logistic_type = models.CharField("logística (canal)", max_length=40, blank=True)
    dispatch_deadline = models.DateTimeField("despachar antes de", null=True, blank=True)
    substatus = models.CharField("subestado", max_length=60, blank=True)
    label_zpl_file = models.FileField("etiqueta ZPL", upload_to="etiquetas/%Y/%m/", null=True, blank=True)
    method = models.CharField("método", max_length=20, choices=Method.choices)
    carrier_name = models.CharField("transporte", max_length=100, blank=True)
    tracking_number = models.CharField("seguimiento", max_length=100, blank=True)
    status = models.CharField("estado", max_length=30, default="pending")
    label_file = models.FileField("etiqueta", upload_to="etiquetas/%Y/%m/", null=True, blank=True)
    shipped_at = models.DateTimeField("despachado", null=True, blank=True)
    address = models.JSONField("domicilio de entrega", null=True, blank=True)  # snapshot del canal
    packages = models.PositiveSmallIntegerField("bultos", null=True, blank=True)  # rótulo de transporte
    label_printed_at = models.DateTimeField("etiqueta impresa", null=True, blank=True)
    label_print_count = models.PositiveSmallIntegerField("veces impresa", default=0)
    # M7: costo del envío que paga el vendedor (ML: /shipments/{id}/costs → senders[].cost).
    seller_cost = models.DecimalField(
        "costo de envío del vendedor", max_digits=14, decimal_places=2, null=True, blank=True
    )

    class Meta:
        verbose_name = "envío"
        verbose_name_plural = "envíos"
        # Lista de pedidos: ordena por la fecha límite de despacho de cada documento.
        indexes = [models.Index(fields=["document", "dispatch_deadline"], name="shipment_doc_deadline_idx")]


class ReturnInfo(models.Model):
    """Datos de recepción de una devolución (uno a uno con el SalesDocument de tipo devolución)."""

    class Source(models.TextChoices):
        ML_CLAIM = "ml_claim", "Reclamo de Mercado Libre"
        MANUAL = "manual", "Cargada a mano"

    document = models.OneToOneField(SalesDocument, on_delete=models.CASCADE, related_name="return_info")
    source = models.CharField("origen", max_length=10, choices=Source.choices)
    claim = models.ForeignKey(
        "conversations.Claim", null=True, blank=True, on_delete=models.SET_NULL, related_name="returns"
    )
    expected_at = models.DateTimeField("esperada desde", auto_now_add=True)
    received_at = models.DateTimeField("recibida", null=True, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    comment = models.TextField("comentario", blank=True)
    adjusted_in_contabilium = models.BooleanField("ajustado en Contabilium", default=False)
    adjusted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    adjusted_at = models.DateTimeField("ajustado", null=True, blank=True)

    class Meta:
        verbose_name = "devolución"
        verbose_name_plural = "devoluciones"


# ── RC-04 · presupuestos y remitos ──────────────────────────────────────────────────────────


class DocumentCounter(models.Model):
    """Último número usado por clave (presupuestos, remitos de cada punto de venta). Se incrementa bloqueando la fila."""

    key = models.CharField("clave", max_length=40, primary_key=True)
    last = models.PositiveIntegerField("último número", default=0)

    class Meta:
        verbose_name = "numerador"
        verbose_name_plural = "numeradores"

    def __str__(self) -> str:
        return f"{self.key}: {self.last}"


class Quote(TimeStampedModel):
    """Presupuesto (RC-04). No reserva ni mueve stock: recién al convertirlo nace un pedido."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Borrador"
        SENT = "sent", "Enviado"
        APPROVED = "approved", "Aprobado"
        REJECTED = "rejected", "Rechazado"
        CONVERTED = "converted", "Convertido"

    number = models.PositiveIntegerField("número", unique=True, editable=False)
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="quotes", verbose_name="cliente"
    )
    title = models.CharField("título", max_length=150, blank=True)
    status = models.CharField(
        "estado", max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    issued_on = models.DateField("fecha")
    valid_until = models.DateField("válido hasta", db_index=True)
    payment_terms = models.CharField("condición de pago", max_length=120, blank=True)
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="vendedor",
    )
    notes = models.TextField("observaciones", blank=True)
    taxed_net = money_field("neto gravado")
    untaxed_net = money_field("no gravado o exento")
    vat_total = money_field("IVA")
    total = money_field("total")
    sent_at = models.DateTimeField("enviado", null=True, blank=True)
    converted_order = models.ForeignKey(
        SalesDocument,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="source_quotes",
        verbose_name="pedido generado",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "presupuesto"
        verbose_name_plural = "presupuestos"
        ordering = ["-issued_on", "-number"]
        permissions = [("approve_quote", "Puede aprobar, rechazar y convertir presupuestos")]

    def __str__(self) -> str:
        return f"Presupuesto {self.number:08d}"

    def is_expired(self, today=None) -> bool:
        """Vencido: pasó la fecha de validez y todavía no se resolvió (ni se convirtió ni se rechazó)."""
        from django.utils import timezone

        today = today or timezone.localdate()
        open_states = (self.Status.DRAFT, self.Status.SENT, self.Status.APPROVED)
        return self.status in open_states and self.valid_until < today

    @property
    def display_status(self) -> str:
        return "Vencido" if self.is_expired() else self.get_status_display()


class QuoteLine(models.Model):
    quote = models.ForeignKey(Quote, on_delete=models.CASCADE, related_name="lines")
    variant = models.ForeignKey("catalog.Variant", null=True, blank=True, on_delete=models.PROTECT)
    sku = models.CharField("SKU", max_length=64, blank=True)
    description = models.CharField("descripción", max_length=300)
    quantity = quantity_field("cantidad")
    unit_price = money_field("precio unitario sin IVA")
    discount_pct = models.DecimalField("bonificación %", max_digits=5, decimal_places=2, default=0)
    vat_rate = models.DecimalField("alícuota IVA %", max_digits=5, decimal_places=2, default=21)
    line_net = money_field("neto de la línea")
    line_vat = money_field("IVA de la línea")

    class Meta:
        verbose_name = "línea de presupuesto"
        verbose_name_plural = "líneas de presupuesto"
        ordering = ["id"]

    def save(self, *args, **kwargs):
        from .quotes import line_amounts

        self.line_net, self.line_vat = line_amounts(
            self.quantity, self.unit_price, self.discount_pct, self.vat_rate
        )
        super().save(*args, **kwargs)


class DeliveryNote(TimeStampedModel):
    """Remito interno «X» (RC-04): numeración propia por punto de venta, sin precios, no mueve stock."""

    point_of_sale = models.PositiveSmallIntegerField("punto de venta", default=1)
    number = models.PositiveIntegerField("número", editable=False)
    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.PROTECT, related_name="delivery_notes", verbose_name="cliente"
    )
    issued_on = models.DateField("fecha")
    address = models.CharField("domicilio de entrega", max_length=300)
    sales_condition = models.CharField("condición de venta", max_length=120, blank=True)
    transport = models.CharField("transporte", max_length=150, blank=True)
    packages = models.PositiveSmallIntegerField("bultos", default=1)
    notes = models.TextField("observaciones", blank=True)
    order = models.ForeignKey(
        SalesDocument,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="delivery_notes",
        verbose_name="pedido",
    )
    quote = models.ForeignKey(
        Quote,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="delivery_notes",
        verbose_name="presupuesto",
    )
    voided_at = models.DateTimeField("anulado", null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "remito"
        verbose_name_plural = "remitos"
        ordering = ["-issued_on", "-point_of_sale", "-number"]
        constraints = [
            models.UniqueConstraint(fields=["point_of_sale", "number"], name="unique_delivery_note_number")
        ]
        permissions = [("void_deliverynote", "Puede anular remitos")]

    def __str__(self) -> str:
        return self.full_number

    @property
    def full_number(self) -> str:
        return f"X {self.point_of_sale:04d}-{self.number:08d}"


class DeliveryNoteLine(models.Model):
    note = models.ForeignKey(DeliveryNote, on_delete=models.CASCADE, related_name="lines")
    order_line = models.ForeignKey(
        SalesLine, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    variant = models.ForeignKey("catalog.Variant", null=True, blank=True, on_delete=models.PROTECT)
    sku = models.CharField("SKU", max_length=64, blank=True)
    description = models.CharField("descripción", max_length=300)
    quantity = quantity_field("cantidad")

    class Meta:
        verbose_name = "línea de remito"
        verbose_name_plural = "líneas de remito"
        ordering = ["id"]
