from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        abstract = True


def money_field(verbose_name: str, **kwargs) -> models.DecimalField:
    """Montos: siempre Decimal(14,2), nunca float."""
    kwargs.setdefault("default", 0)
    return models.DecimalField(verbose_name, max_digits=14, decimal_places=2, **kwargs)


def quantity_field(verbose_name: str, **kwargs) -> models.DecimalField:
    """Cantidades: Decimal(12,3) para soportar unidades fraccionarias a futuro."""
    kwargs.setdefault("default", 0)
    return models.DecimalField(verbose_name, max_digits=12, decimal_places=3, **kwargs)


CURRENCY_CHOICES = [("ARS", "Peso argentino"), ("USD", "Dólar")]


class DataSource(models.Model):
    """Fuente de verdad por tipo de dato (principio ERP n.º 2)."""

    class DataType(models.TextChoices):
        STOCK = "stock", "Stock"
        PRICE = "price", "Precios"
        PRODUCT = "product", "Productos"
        CUSTOMER = "customer", "Clientes"
        INVOICE = "invoice", "Facturación"

    class Source(models.TextChoices):
        CONTABILIUM = "contabilium", "Contabilium"
        SYSTEM = "system", "Sistema Deutsch"

    data_type = models.CharField("tipo de dato", max_length=20, choices=DataType.choices, unique=True)
    source = models.CharField("fuente de verdad", max_length=20, choices=Source.choices)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    changed_at = models.DateTimeField("cambiado", auto_now=True)

    class Meta:
        verbose_name = "fuente de verdad"
        verbose_name_plural = "fuentes de verdad"
        permissions = [("change_source_of_truth", "Puede cambiar la fuente de verdad de un dato")]

    def __str__(self) -> str:
        return f"{self.get_data_type_display()}: {self.get_source_display()}"


class WorkerHeartbeat(models.Model):
    """Una fila por worker; la actualiza una tarea periodica y la lee /health/."""

    name = models.CharField(max_length=50, unique=True, default="default")
    beat_at = models.DateTimeField()

    class Meta:
        verbose_name = "latido del worker"


class UsageEvent(models.Model):
    """Registro de uso del panel (M10-01, DDEV-68), para comparar antes/después del front nuevo.

    Qué se guarda y qué NO (decisión de privacidad, documentada en docs/ux/metricas-de-uso.md):
    - SÍ: tipo de evento, pantalla (clave del registro de navegación), rol, diseño (v1/v2), duración
      en el servidor, código de respuesta y un dato chico sin contenido (cantidad de resultados,
      largo de lo buscado, nombre del formulario y de los campos con error).
    - NO: usuario, IP, texto buscado, valores de formularios, contraseñas ni datos de clientes.
    Se apaga con USAGE_METRICS_ENABLED=False y se borra solo a los USAGE_RETENTION_DAYS días.
    """

    class Kind(models.TextChoices):
        PAGE = "page", "Pantalla abierta"
        SEARCH = "search", "Búsqueda global"
        FORM_ERROR = "form_error", "Formulario con errores"
        SERVER_ERROR = "server_error", "Error del sistema"

    created_at = models.DateTimeField("fecha", auto_now_add=True, db_index=True)
    kind = models.CharField("tipo", max_length=16, choices=Kind.choices, db_index=True)
    screen = models.CharField("pantalla", max_length=40, blank=True, db_index=True)
    role = models.CharField("rol", max_length=40, blank=True)
    layout = models.CharField("diseño", max_length=4, blank=True)
    duration_ms = models.PositiveIntegerField("duración (ms)", default=0)
    status_code = models.PositiveSmallIntegerField("respuesta", default=200)
    detail = models.CharField("detalle sin datos personales", max_length=200, blank=True)
    count = models.IntegerField("cantidad", null=True, blank=True)

    class Meta:
        verbose_name = "evento de uso"
        verbose_name_plural = "eventos de uso"
        ordering = ["-created_at"]
        permissions = [("view_usage_metrics", "Puede ver las métricas de uso del panel")]


class CompanySettings(models.Model):
    """Datos de la empresa y parámetros generales (RC-01, DDEV-99). Una sola fila.

    Es la única fuente de los datos fiscales y del logo: facturación, remitos, recibos y reportes los
    leen con `apps.core.company.get_company()`, nunca copiándolos.
    """

    class VatCondition(models.TextChoices):
        RESPONSABLE_INSCRIPTO = "RI", "Responsable Inscripto"
        MONOTRIBUTO = "MT", "Monotributo"
        EXENTO = "EX", "IVA Exento"

    class Personeria(models.TextChoices):
        JURIDICA = "J", "Persona jurídica"
        FISICA = "F", "Persona humana"

    class Rounding(models.TextChoices):
        NONE = "none", "Sin redondeo"
        CENTS_5 = "5", "A los 5 centavos"
        CENTS_10 = "10", "A los 10 centavos"
        PESO = "100", "Al peso"

    legal_name = models.CharField("razón social", max_length=150, blank=True)
    trade_name = models.CharField("nombre de fantasía", max_length=150, blank=True)
    cuit = models.CharField("CUIT", max_length=11, blank=True)
    vat_condition = models.CharField(
        "condición frente al IVA",
        max_length=2,
        choices=VatCondition.choices,
        default=VatCondition.RESPONSABLE_INSCRIPTO,
    )
    personeria = models.CharField(
        "personería", max_length=1, choices=Personeria.choices, default=Personeria.JURIDICA
    )
    activity_start = models.DateField("inicio de actividades", null=True, blank=True)
    iibb_number = models.CharField("Ingresos Brutos (número)", max_length=30, blank=True)
    fiscal_street = models.CharField("domicilio fiscal", max_length=200, blank=True)
    fiscal_city = models.CharField("localidad", max_length=100, blank=True)
    fiscal_province = models.CharField("provincia", max_length=60, blank=True)
    fiscal_postal_code = models.CharField("código postal", max_length=10, blank=True)
    email = models.EmailField("email de contacto", blank=True)
    phone = models.CharField("teléfono", max_length=40, blank=True)
    logo = models.FileField("logo", upload_to="empresa/", blank=True)
    default_due_days = models.PositiveSmallIntegerField(
        "días de vencimiento de cobro por defecto", default=0, help_text="0 = contado."
    )
    price_decimals = models.PositiveSmallIntegerField("decimales de precio", default=2)
    stock_decimals = models.PositiveSmallIntegerField("decimales de stock", default=0)
    rounding = models.CharField(
        "redondeo del total", max_length=4, choices=Rounding.choices, default=Rounding.NONE
    )
    price_rounding = models.PositiveIntegerField(
        "redondeo de precios (RC-03)",
        default=0,
        help_text="Los precios calculados por costo y rentabilidad se redondean al múltiplo de este valor, "
        "por ejemplo 100 deja 19.360 en 19.400. 0 = sin redondeo.",
    )
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        verbose_name = "datos de la empresa"
        verbose_name_plural = "datos de la empresa"
        permissions = [("change_company_settings", "Puede cambiar los datos de la empresa")]

    def __str__(self) -> str:
        return self.legal_name or "Empresa"

    def save(self, *args, **kwargs):
        self.pk = 1  # fila única
        super().save(*args, **kwargs)

    @property
    def fiscal_address(self) -> str:
        parts = [self.fiscal_street, self.fiscal_city, self.fiscal_province]
        return ", ".join(p for p in parts if p) + (
            f" ({self.fiscal_postal_code})" if self.fiscal_postal_code else ""
        )
