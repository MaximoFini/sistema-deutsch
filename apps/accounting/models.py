"""Núcleo contable (RC-02, DDEV-100). Este módulo no importa modelos de ventas, stock, mayorista ni integraciones:
los demás módulos le avisan lo que pasó con `services.post_event` y el motor arma el asiento."""

from django.conf import settings
from django.db import models


class Account(models.Model):
    """Cuenta del plan. Las que tienen hijas son carpetas y no reciben asientos."""

    code = models.CharField("código", max_length=20, unique=True)
    name = models.CharField("nombre", max_length=150)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    allows_manual = models.BooleanField("admite asiento manual", default=True)
    is_active = models.BooleanField("activa", default=True)

    class Meta:
        verbose_name = "cuenta"
        verbose_name_plural = "plan de cuentas"
        ordering = ["code"]
        permissions = [
            ("view_ledger", "Puede ver diario, mayor, balances y reportes contables"),
            ("add_manual_entry", "Puede cargar asientos manuales"),
            ("delete_manual_entry", "Puede borrar asientos manuales"),
            ("change_posting_rules", "Puede cambiar el plan de cuentas y las cuentas por rol"),
            ("reprocess_entries", "Puede reprocesar asientos pendientes"),
            ("close_period", "Puede cambiar la fecha de restricción y cerrar el ejercicio"),
            ("manage_cost_centers", "Puede administrar los centros de costo"),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    @property
    def kind(self) -> str:
        """asset, liability, equity, income o expense: sale de la raíz del código."""
        return {"1": "asset", "2": "liability", "3": "equity", "4": "income", "5": "expense"}.get(
            self.code[:1], "asset"
        )

    @property
    def is_result(self) -> bool:
        return self.kind in ("income", "expense")

    @property
    def is_postable(self) -> bool:
        return not self.children.exists()


class AccountRole(models.Model):
    """Qué cuenta usa cada rol (equivale a «Configurar asientos automáticos»)."""

    role = models.CharField("rol", max_length=60, unique=True)
    label = models.CharField("descripción", max_length=150, blank=True)
    account = models.ForeignKey(
        Account, null=True, blank=True, on_delete=models.PROTECT, related_name="roles"
    )

    class Meta:
        verbose_name = "cuenta por rol"
        verbose_name_plural = "cuentas por rol"
        ordering = ["role"]

    def __str__(self) -> str:
        return f"{self.role} → {self.account or 'sin configurar'}"


class PostingRule(models.Model):
    """Regla de asiento de un tipo de evento: lista de líneas {side: debit|credit, role, component}."""

    event_type = models.CharField("tipo de evento", max_length=60, unique=True)
    label = models.CharField("descripción", max_length=200, blank=True)
    lines = models.JSONField("líneas")
    is_active = models.BooleanField("activa", default=True)

    class Meta:
        verbose_name = "regla de asiento"
        verbose_name_plural = "reglas de asiento"
        ordering = ["event_type"]


class CostCenter(models.Model):
    """Centro de costo de dos niveles: el centro (Local, Online…) y sus ítems."""

    name = models.CharField("nombre", max_length=100)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="items")
    order = models.PositiveSmallIntegerField("orden", default=0)

    class Meta:
        verbose_name = "centro de costo"
        verbose_name_plural = "centros de costo"
        ordering = ["order", "name"]
        constraints = [models.UniqueConstraint(fields=["parent", "name"], name="unique_cost_center_name")]

    def __str__(self) -> str:
        return f"{self.parent.name} › {self.name}" if self.parent_id else self.name

    @property
    def level(self) -> int:
        return 2 if self.parent_id else 1


class ChannelCostCenter(models.Model):
    """Canal de venta → centro de costo (se asigna solo). `channel_code` es el código del canal."""

    channel_code = models.CharField("canal", max_length=30, unique=True)
    cost_center = models.ForeignKey(CostCenter, on_delete=models.PROTECT, related_name="channels")

    class Meta:
        verbose_name = "centro por canal"
        verbose_name_plural = "centros por canal"


class AccountingSettings(models.Model):
    """Fila única: fechas que cierran el período."""

    restriction_date = models.DateField(
        "fecha de restricción de carga", null=True, blank=True,
        help_text="No se puede crear, editar ni anular nada con fecha anterior o igual a esta.",
    )  # fmt: skip
    fiscal_year_end = models.DateField("fecha de cierre del ejercicio", null=True, blank=True)

    class Meta:
        verbose_name = "configuración contable"
        verbose_name_plural = "configuración contable"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


class JournalEntry(models.Model):
    class Status(models.TextChoices):
        POSTED = "posted", "Registrado"
        REVERSED = "reversed", "Revertido"

    date = models.DateField("fecha", db_index=True)
    description = models.CharField("leyenda", max_length=300)
    origin = models.CharField("origen", max_length=60, db_index=True)  # event_type o "manual_entry"
    is_manual = models.BooleanField("manual", default=False)
    is_template = models.BooleanField("asiento modelo", default=False)
    source_key = models.CharField(max_length=120, blank=True, db_index=True)
    version = models.PositiveSmallIntegerField(default=1)
    status = models.CharField("estado", max_length=10, choices=Status.choices, default=Status.POSTED)
    reverses = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by"
    )
    reason = models.CharField("motivo", max_length=255, blank=True)
    currency = models.CharField(max_length=3, default="ARS")
    exchange_rate = models.DecimalField(max_digits=14, decimal_places=4, default=1)
    party = models.CharField("cliente o proveedor", max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "asiento"
        verbose_name_plural = "asientos"
        ordering = ["-date", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["source_key", "version"],
                condition=~models.Q(source_key=""),
                name="unique_entry_source_version",
            )
        ]

    def __str__(self) -> str:
        return f"Asiento #{self.pk} · {self.date:%d/%m/%Y} · {self.description}"

    def save(self, *args, **kwargs):
        # Un asiento registrado no se edita: se revierte. Solo cambia su estado (al revertirlo) o es nuevo.
        if self.pk and not self.is_manual:
            original = JournalEntry.objects.filter(pk=self.pk).values("description", "date", "origin").first()
            if original and (
                original["description"] != self.description
                or original["date"] != self.date
                or original["origin"] != self.origin
            ):
                raise ValueError("Un asiento automático no se edita: se revierte y se genera uno nuevo.")
        super().save(*args, **kwargs)


class JournalLine(models.Model):
    entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="lines")
    debit = models.DecimalField("debe", max_digits=14, decimal_places=2, default=0)
    credit = models.DecimalField("haber", max_digits=14, decimal_places=2, default=0)
    cost_center = models.ForeignKey(
        CostCenter, null=True, blank=True, on_delete=models.PROTECT, related_name="lines"
    )

    class Meta:
        verbose_name = "línea de asiento"
        verbose_name_plural = "líneas de asiento"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(debit__gte=0) & models.Q(credit__gte=0), name="journal_line_non_negative"
            )
        ]

    def save(self, *args, **kwargs):
        if self.pk and not self.entry.is_manual:
            raise ValueError("Las líneas de un asiento automático no se editan: se revierte el asiento.")
        super().save(*args, **kwargs)


class PendingAccountingEvent(models.Model):
    """Un evento que no se pudo convertir en asiento (cuenta sin configurar, no cierra o período cerrado)."""

    source_key = models.CharField(max_length=120, unique=True)
    event_type = models.CharField(max_length=60)
    payload = models.JSONField()
    error = models.CharField(max_length=400)
    attempts = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "evento contable pendiente"
        verbose_name_plural = "eventos contables pendientes"
        ordering = ["-created_at"]
