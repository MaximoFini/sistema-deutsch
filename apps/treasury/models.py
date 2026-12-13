"""Tesorería (RC-11, DDEV-109): cajas, bancos y billeteras, libro de movimientos de solo altas, transferencias,
medios de cobro, extractos bancarios y conciliación.

Este módulo no tiene claves foráneas a ventas, mayorista ni contabilidad: los cobros llegan por señales de
`apps.sales.signals` y los asientos salen por `apps.accounting.services.post_event`.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TimeStampedModel, money_field


def today():
    return timezone.localdate()


class TreasuryAccount(TimeStampedModel):
    """Dónde está la plata: una caja de efectivo, una cuenta de banco o una billetera (Mercado Pago, Pago Nube)."""

    class Kind(models.TextChoices):
        CASH = "cash", "Caja"
        BANK = "bank", "Banco"
        WALLET = "wallet", "Billetera"

    kind = models.CharField("tipo", max_length=10, choices=Kind.choices, default=Kind.CASH)
    name = models.CharField("nombre", max_length=120, unique=True)
    bank_name = models.CharField("banco o proveedor", max_length=120, blank=True)
    account_number = models.CharField("número, CBU o alias", max_length=80, blank=True)
    currency = models.CharField("moneda", max_length=3, default="ARS", editable=False)
    opening_balance = money_field("saldo inicial")
    opening_date = models.DateField("fecha del saldo inicial", default=today)
    is_active = models.BooleanField("activa", default=True)
    deactivated_on = models.DateField("fecha de baja", null=True, blank=True, editable=False)
    ledger_account_code = models.CharField(
        "cuenta contable (código)",
        max_length=20,
        blank=True,
        help_text="Opcional. Si está, los movimientos con contrapartida generan asiento (con contabilidad encendida).",
    )
    notes = models.TextField("notas", blank=True)

    class Meta:
        verbose_name = "cuenta de tesorería"
        verbose_name_plural = "cuentas de tesorería"
        ordering = ["kind", "name"]
        permissions = [
            ("manage_accounts", "Puede administrar cuentas, conceptos y medios de cobro de tesorería")
        ]

    def __str__(self) -> str:
        return self.name


class Concept(models.Model):
    """Catálogo de conceptos de caja y banco (comisiones, impuestos, retenciones, cobros…)."""

    name = models.CharField("nombre", max_length=100, unique=True)
    code = models.CharField("código del sistema", max_length=20, unique=True, null=True, blank=True)
    is_active = models.BooleanField("activo", default=True)

    class Meta:
        verbose_name = "concepto"
        verbose_name_plural = "conceptos de tesorería"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class FundsTransfer(TimeStampedModel):
    """Movimiento de fondos entre dos cuentas: deja un egreso en el origen y un ingreso en el destino."""

    from_account = models.ForeignKey(TreasuryAccount, on_delete=models.PROTECT, related_name="transfers_out")
    to_account = models.ForeignKey(TreasuryAccount, on_delete=models.PROTECT, related_name="transfers_in")
    date = models.DateField("fecha")
    amount = money_field("importe")
    description = models.CharField("observaciones", max_length=300, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reverted_at = models.DateTimeField("revertida", null=True, blank=True)
    reverted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    revert_reason = models.CharField("motivo de la reversión", max_length=300, blank=True)

    class Meta:
        verbose_name = "transferencia entre cuentas"
        verbose_name_plural = "transferencias entre cuentas"
        ordering = ["-date", "-id"]

    def __str__(self) -> str:
        return f"{self.from_account} → {self.to_account} ${self.amount}"


class Movement(TimeStampedModel):
    """Libro de solo altas: un movimiento no se edita ni se borra, se revierte con un contramovimiento."""

    class Direction(models.TextChoices):
        IN = "in", "Ingreso"
        OUT = "out", "Egreso"

    class Method(models.TextChoices):
        CASH = "cash", "Efectivo"
        CHECK = "check", "Cheque"
        CURRENT_ACCOUNT = "current_account", "Cuenta corriente"
        DEBIT = "debit", "Tarjeta de débito"
        CREDIT = "credit", "Tarjeta de crédito"
        TICKET = "ticket", "Ticket"
        TRANSFER = "transfer", "Transferencia"
        OTHER = "other", "Otro"

    class Origin(models.TextChoices):
        MANUAL = "manual", "Manual"
        PAYMENT = "payment", "Cobro de un pedido"
        TRANSFER = "transfer", "Transferencia entre cuentas"
        IMPORT = "import", "Extracto bancario"
        REVERSAL = "reversal", "Contramovimiento"

    account = models.ForeignKey(TreasuryAccount, on_delete=models.PROTECT, related_name="movements")
    date = models.DateField("fecha", db_index=True)
    direction = models.CharField("tipo", max_length=3, choices=Direction.choices)
    amount = money_field("importe")
    concept = models.ForeignKey(Concept, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    method = models.CharField("medio de pago", max_length=20, choices=Method.choices, blank=True)
    reference = models.CharField("referencia o ticket", max_length=100, blank=True)
    description = models.CharField("observaciones", max_length=300, blank=True)
    origin = models.CharField("origen", max_length=10, choices=Origin.choices, default=Origin.MANUAL)
    source_ref = models.CharField("documento de origen", max_length=80, blank=True, db_index=True)
    source_key = models.CharField(max_length=100, null=True, blank=True, unique=True)
    counter_account_code = models.CharField("contrapartida contable (código)", max_length=20, blank=True)
    transfer = models.ForeignKey(
        FundsTransfer, null=True, blank=True, on_delete=models.PROTECT, related_name="legs"
    )
    reverses = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversal"
    )
    reason = models.CharField("motivo", max_length=300, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "movimiento"
        verbose_name_plural = "movimientos"
        ordering = ["-date", "-id"]
        permissions = [("revert_movement", "Puede revertir movimientos de tesorería")]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="treasury_movement_amount_gt_0")
        ]

    def __str__(self) -> str:
        return f"{self.date:%d/%m/%Y} {self.get_direction_display()} ${self.amount} · {self.account}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Los movimientos no se editan: se corrigen con un contramovimiento.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Los movimientos no se borran: se corrigen con un contramovimiento.")

    @property
    def signed_amount(self):
        return self.amount if self.direction == self.Direction.IN else -self.amount

    @property
    def is_reverted(self) -> bool:
        return hasattr(self, "reversal")


class CollectionRule(models.Model):
    """Medio de cobro → cuenta de tesorería por defecto. Sin regla, el cobro no genera movimiento."""

    method = models.CharField("medio de cobro", max_length=20, unique=True)
    account = models.ForeignKey(TreasuryAccount, on_delete=models.PROTECT, related_name="collection_rules")
    is_active = models.BooleanField("activa", default=True)

    class Meta:
        verbose_name = "medio de cobro"
        verbose_name_plural = "medios de cobro"
        ordering = ["method"]

    def __str__(self) -> str:
        return f"{self.method} → {self.account}"


class StatementImport(TimeStampedModel):
    account = models.ForeignKey(TreasuryAccount, on_delete=models.PROTECT, related_name="statement_imports")
    file_name = models.CharField("archivo", max_length=200)
    total_rows = models.PositiveIntegerField("filas", default=0)
    imported_rows = models.PositiveIntegerField("filas nuevas", default=0)
    skipped_rows = models.PositiveIntegerField("filas repetidas", default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "importación de extracto"
        verbose_name_plural = "importaciones de extracto"
        ordering = ["-created_at"]


class StatementLine(models.Model):
    """Una línea del extracto del banco. `amount` lleva signo: positivo es ingreso y negativo, egreso."""

    account = models.ForeignKey(TreasuryAccount, on_delete=models.PROTECT, related_name="statement_lines")
    statement = models.ForeignKey(StatementImport, on_delete=models.CASCADE, related_name="lines")
    date = models.DateField("fecha")
    description = models.CharField("concepto", max_length=300, blank=True)
    reference = models.CharField("referencia", max_length=100, blank=True)
    category = models.CharField("categoría", max_length=100, blank=True)
    amount = money_field("importe")
    dedupe_key = models.CharField(max_length=160)
    movement = models.OneToOneField(
        Movement, null=True, blank=True, on_delete=models.PROTECT, related_name="statement_line"
    )
    reconciled_at = models.DateTimeField(null=True, blank=True)
    reconciled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "línea de extracto"
        verbose_name_plural = "líneas de extracto"
        ordering = ["date", "id"]
        default_permissions = ("view",)
        permissions = [
            ("import_statement", "Puede importar extractos bancarios"),
            ("reconcile_statement", "Puede conciliar movimientos contra el extracto"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["account", "dedupe_key"], name="treasury_statement_line_unique")
        ]
