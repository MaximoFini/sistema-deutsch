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
