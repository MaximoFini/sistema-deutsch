# Design: Códigos QR y etiquetas de variantes

**Status:** Approved (2026-12-14)
**Last updated:** 2026-12-14
**Requirements:** [requirements.md](./requirements.md)

## Overview

Una app nueva, `apps/labeling`, guarda un código por variante en su propia tabla, genera las etiquetas en PDF con ReportLab y ofrece dos pantallas: la de **etiquetado** (lista con avance, impresión y reimpresión) y la de **escaneo** (cámara del teléfono, lector USB o ingreso manual). El código vive aparte de `Variant.barcode` para que las importaciones de Tiendanube y Contabilium, que escriben `barcode`, nunca lo pisen y para que nunca viaje a un canal como GTIN.

## Architecture

```mermaid
graph LR
    V[Variant] -- alta o reactivación --> S[signal]
    S --> C[(VariantCode)]
    A[Admin: generar códigos] --> C
    C --> P[Generador de PDF ReportLab]
    P --> L[Etiqueta 60x40 mm]
    T[Teléfono / lector USB] --> R[GET resolver código]
    R --> C
    T --> F[POST verificar]
    F --> C
    C --> AU[(Auditoría)]
```

Piezas:

| Pieza | Dónde | Qué hace |
|---|---|---|
| Modelos y generación de códigos | `apps/labeling/models.py`, `codes.py` | `VariantCode`, `LabelPrintLog`, `LabelSize`, `PlacementRule`; `assign_code(variant)` idempotente |
| Alta automática | `apps/labeling/signals.py` | `post_save` de `Variant` crea el código si falta y la variante está activa |
| Etiqueta PDF | `apps/labeling/pdf.py` | Dibuja la etiqueta (QR, texto, franja) y arma el PDF por lotes |
| Pantalla de etiquetado | `apps/labeling/views.py`, `templates/labeling/` | Lista, filtros, avance, impresión, reimpresión |
| Pantalla de escaneo | `templates/labeling/scan.html`, `static/panel/scan.js` | Lee el QR con cámara, lector USB o teclado |
| Ajustes | `apps/labeling/views.py` | Tamaños de etiqueta y lugares del envase por categoría |
| Comando | `manage.py generar_codigos` | Generación masiva inicial, idempotente |

Cambios a código existente, mínimos: la búsqueda del catálogo y de pedidos acepta también el código de etiqueta; el panel de calidad de datos usa el código de etiqueta en vez de `barcode` para "sin código"; se agrega la entrada del menú en `core/navigation.py`; se agregan los permisos a `accounts/roles.py`.

## Data model

```python
class VariantCode(TimeStampedModel):
    variant = OneToOneField(Variant, PROTECT, related_name="label_code")
    code = CharField(max_length=16, unique=True)      # "DEU-000123", se arma con el id
    printed_at = DateTimeField(null=True)             # primera impresión
    printed_by = ForeignKey(User, null=True, PROTECT)
    print_count = PositiveIntegerField(default=0)
    verified_at = DateTimeField(null=True)            # primer escaneo correcto en modo etiquetado
    verified_by = ForeignKey(User, null=True, PROTECT)

class LabelPrintLog(models.Model):
    variant_code = ForeignKey(VariantCode, PROTECT, related_name="prints")
    user = ForeignKey(User, PROTECT)
    printed_at = DateTimeField(auto_now_add=True)
    size = ForeignKey("LabelSize", PROTECT)
    reason = CharField(max_length=120, blank=True)    # "dañada", "perdida", vacío en la primera

class LabelSize(TimeStampedModel):
    name = CharField(max_length=40)                   # "60 x 40 mm"
    width_mm = PositiveSmallIntegerField()
    height_mm = PositiveSmallIntegerField()
    is_default = BooleanField(default=False)          # una sola por defecto; se siembra 60 x 40

class PlacementRule(TimeStampedModel):
    category = CharField(max_length=150, unique=True) # nombre de categoría, igual a Product.category
    text = CharField(max_length=60)                   # "Cara lateral de la bolsa"
```

Decisiones del modelo:

- **El número sale del `id` de `VariantCode`** (autoincremental). `code = f"{PREFIX}{id:06d}"`, con `PREFIX = "DEU-"` en settings. Como las filas nunca se borran (`PROTECT`), un código no se reutiliza aunque la variante se desactive.
- **Se crea en dos pasos dentro de una transacción**: `create` con un código provisorio único, luego se actualiza con el definitivo.
- **`Variant.barcode` no se toca.** Sigue siendo el código externo que traen los importadores.
- **Estados derivados**, sin campo propio: "sin imprimir" (`printed_at` nulo), "impresa" (`printed_at` y `verified_at` nulo), "verificada" (`verified_at`). Una reimpresión no borra la verificación.
- **Migración**: crea las cuatro tablas y siembra la medida 60 × 40 mm y la lista inicial de lugares por categoría. Los códigos no se generan en la migración: lo hace `generar_codigos`.

### Lugares del envase (propuesta inicial, para que los corrijas)

| Categoría | Texto de la franja |
|---|---|
| Gorras | Bolsa, cara trasera |
| Trajes de baño, Mallas de competición, Indumentaria | Bolsa, esquina inferior derecha |
| Antiparras | Dorso de la caja |
| Accesorios, Técnica y entrenamiento | Sobre el producto, cara lateral |
| Equipamiento de pileta, Fitness | Sobre el producto, cara lateral |
| Bolsos, Merchandising | Etiqueta interior, costado |

Si una categoría no figura, la franja lleva solo "Pegar en: producto · variante".

## Interfaces / contracts

Todas las vistas usan `PanelPermissionRequiredMixin`. Permisos nuevos: `labeling.manage_codes` (Administrador) y `labeling.operate_labels` (Administrador y Depósito).

### `GET /etiquetas/`

- **Input:** filtros `q`, `categoria`, `producto`, `estado` (sin imprimir / impresa / verificada), `page`.
- **Output:** lista de variantes activas con foto, nombre, atributos, SKU, código y estado; avance "X de Y verificadas".
- **Errors:** sin permiso → 403 con el mensaje estándar del panel.

### `POST /etiquetas/generar/`

- **Permiso:** `manage_codes`.
- **Efecto:** `assign_code` para toda variante activa sin código; auditoría `labeling.codes_generated` con la cantidad.
- **Output:** redirige a la lista con "N códigos generados, M ya existían".

### `POST /etiquetas/pdf/`

- **Input:** `ids[]` de variantes o `categoria`, `producto`, o `pendientes=1`; `size_id` opcional.
- **Output:** `application/pdf`, una etiqueta por página del tamaño elegido, ordenado por categoría, producto y variante.
- **Efecto:** marca `printed_at` (si estaba vacío), suma `print_count` y registra `LabelPrintLog`; auditoría `labeling.labels_printed`.
- **Errors:** selección vacía → vuelve a la lista con el aviso, sin PDF; variante sin código o inactiva → se omite y se avisa.

### `POST /etiquetas/variante/<pk>/reimprimir/`

- **Input:** `reason` opcional.
- **Efecto:** como el anterior para una sola variante, con el mismo código.

### `GET /etiquetas/escanear/`

Página con la cámara, un campo para lector USB o ingreso manual y un interruptor "Verificar al escanear".

### `GET /etiquetas/api/resolver/?code=DEU-000123`

- **Output:** `200 {found, code, sku, product, attributes, photo_url, active, state}`; `404 {found: false}`.
- **Efecto:** ninguno; no modifica datos.

### `POST /etiquetas/api/verificar/`

- **Input:** `{code}`.
- **Efecto:** si la variante está activa, marca `verified_at` y `verified_by` la primera vez; es idempotente.
- **Errors:** código inexistente → 404; variante inactiva → 409 con el motivo; ambos sin marcar nada.

### Módulo `pdf.py`

```python
def draw_label(c: Canvas, v: Variant, size: LabelSize) -> None
def build_labels_pdf(variants: Iterable[Variant], size: LabelSize) -> bytes
def fit_name(text: str, max_width_mm: float) -> tuple[list[str], float]  # líneas y tamaño de letra
```

`fit_name` parte desde 8 pt y baja a 7 y 6,5 pt si no entra en dos líneas; después usa tres líneas a 6 pt (en varios productos el color va al final del nombre y no hay que perderlo); si aun así no entra, corta con "..." en la tercera línea. La línea de talle y color nunca se corta.

## Key flows

```mermaid
sequenceDiagram
    participant D as Depósito
    participant P as Pantalla de etiquetado
    participant S as Servidor
    participant Q as Escaneo (teléfono)
    D->>P: elige categoría y "solo pendientes"
    P->>S: POST /etiquetas/pdf/
    S-->>P: PDF por producto y variante (marca impresas)
    D->>D: imprime y pega cada etiqueta
    D->>Q: abre escaneo, enciende "Verificar"
    Q->>S: GET resolver?code=...
    S-->>Q: producto, variante, foto
    D->>Q: confirma que es el producto correcto
    Q->>S: POST verificar {code}
    S-->>Q: verificada, avance X de Y
```

**Lectura del QR.** El navegador usa `BarcodeDetector` donde existe (Chrome en Android) y, si no, una librería JavaScript de lectura de QR incluida en `static/panel/vendor/` (jsQR, licencia MIT, unos 130 KB). No depende de ninguna red externa. La cámara exige HTTPS o `localhost`. Si el navegador no la ofrece o el usuario la rechaza, queda el campo de texto. Un lector USB escribe el código y envía Enter, que llama a la misma acción que la cámara.

**Alta automática.** Una variante nueva activa recibe su código en el mismo momento por la señal `post_save`. Una variante reactivada sin código también. El importador de Tiendanube y el de Contabilium crean variantes con `Variant.objects.create`, así que quedan cubiertos.

**Generación inicial.** `manage.py generar_codigos` recorre las variantes activas sin código y lo asigna. Se corre una vez en producción después de la migración. Repetirlo no cambia nada.

## Trade-offs and alternatives considered

| Opción | Ventajas | Desventajas | ¿Elegida? |
|---|---|---|---|
| Tabla propia `VariantCode` con el número del `id` | Los importadores no la tocan; el código nunca se reutiliza; guarda el estado de etiquetado en un lugar | Una tabla más | Sí |
| Guardar el código en `Variant.barcode` | No hay tabla nueva | Los importadores de Tiendanube y Contabilium lo sobreescriben con el código externo; riesgo de enviarlo a un canal como GTIN | No: rompería el requisito de no mezclar códigos |
| Código derivado del SKU | Sin tabla | Cambia si se renombra el SKU; 143 SKU son solo números | No |
| QR con dirección web | Cualquier cámara abre el producto | Depende del dominio y de internet; hay que cambiar etiquetas si cambia el dominio | No |
| Código de barras lineal Code128 | Lo lee cualquier lector | Se lee peor con cámara, ocupa más lugar en etiquetas chicas | No |
| Lectura de QR solo con `BarcodeDetector` | Sin librería | No funciona en iPhone | No: se suma jsQR como respaldo |
| Marcar "verificada" al imprimir | Más simple | No prueba que la etiqueta quedó en el producto correcto | No: verificar es escanear |

## Requirement traceability

| Requisito | Dónde se resuelve |
|---|---|
| US-1 (código único e inmutable) | `VariantCode`, `assign_code`, `generar_codigos`, señal `post_save` |
| US-2 (etiqueta) | `draw_label`, `fit_name`, `LabelSize`, `PlacementRule` |
| US-3 (lotes por producto) | `POST /etiquetas/pdf/` con orden por categoría, producto y variante |
| US-4 (pantalla de etiquetado) | `GET /etiquetas/`, estados derivados, avance |
| US-5 (escaneo) | `escanear`, `resolver`, `verificar`, `scan.js`, lector USB y manual |
| US-6 (reimpresión) | `reimprimir`, `LabelPrintLog` |
| US-7 (permisos y registro) | `manage_codes`, `operate_labels`, `audit.record` en cada acción |
| US-8 (no mezclar con canales) | Tabla aparte, `Variant.barcode` intacto, prueba de que los adaptadores no leen el código de etiqueta |

## Open questions / risks

- **Descarga de jsQR:** hay que bajar un archivo (MIT, unos 130 KB) al repositorio. Lo hago solo con tu permiso explícito, en la fase de implementación.
- **HTTPS:** hasta que haya servidor con dominio y certificado, el escaneo con cámara funciona solo en la computadora local; en el teléfono sirve el campo manual y el lector USB. Podemos probar con un túnel temporal si hace falta.
- **Impresora:** el PDF queda a 60 × 40 mm. Si la impresora térmica pide otra medida o márgenes, se ajusta en `LabelSize` sin tocar el código.
- **Tipografía:** la etiqueta usa Helvetica de ReportLab, que cubre acentos y la "ñ". Si aparece un carácter fuera de ese conjunto en algún nombre, se reemplaza por "?".
- **Calidad de impresión:** el QR de 20 mm con corrección de errores nivel M se lee bien en térmica de 203 dpi. Hay que imprimir una hoja de prueba antes del lote completo.
- **Lugar del envase:** la lista inicial es una propuesta mía; hay que corregirla con quien conoce los envases.
