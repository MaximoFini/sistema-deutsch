# Integración con ARCA (ex AFIP): facturación electrónica desde el sistema Deutsch

- **Estado:** propuesta para revisar. Es solo documentación: no hay código ni se tocó ARCA.
- **Fecha de redacción:** 2026-12-15.
- **Tickets relacionados:** RC-05 (DDEV-103) factura A/B con ARCA, RC-06 (DDEV-104) comprobante, facturación automática y notas de crédito, RC-03 (padrón de ARCA para clientes), RC-17 (condicional: percepciones, FCE, multimoneda).
- **Base ya escrita:** `docs/contabilium/01-facturacion.md` (sección 5.9 y tickets F-1, F-2, F-3) y `specs/reemplazo-contabilium/`. Este documento los reemplaza como guía de ejecución: verifica contra las fuentes oficiales lo que allá estaba marcado como [inferido] y agrega el paso a paso para Deutsch.
- **Convención:** todo lo que no pude confirmar en una fuente oficial está marcado **A VERIFICAR**. Cada dato técnico clave lleva su URL. Al final (sección 7) hay una lista de las URLs oficiales.

---

## 1. Resumen

1. ARCA obliga a emitir facturas electrónicas. Un sistema propio las pide por internet a dos servicios web de ARCA: **WSAA** (te da un "pase" de acceso, el token) y **WSFEv1** (te autoriza cada comprobante y devuelve el **CAE**, el código que lo hace válido).
2. Hoy factura el contador desde Tienda Manager (respuesta del 2026-12-09, `docs/contabilium/plan-de-implementacion.md`). Con este trabajo el sistema Deutsch pasa a emitir las facturas, y Contabilium, que fue descartado, deja de ser el dueño de la facturación (`DataSource` "invoice").
3. Comprobantes a emitir, si Deutsch es Responsable Inscripto (como está cargado por defecto en `CompanySettings`; **confirmar con el contador**): **Factura A** (a clientes Responsables Inscriptos y Monotributistas), **Factura B** (a consumidores finales, exentos e IVA no alcanzado), y sus **notas de crédito (A y B)** y **notas de débito (A y B)**.
4. Si Deutsch fuera Monotributista, solo se emite **Factura C** (con NC y ND C). El sistema debe decidir el tipo según la condición del emisor, no dejarlo fijo.
5. Fuera de la primera versión: factura de exportación (WSFEX), factura de crédito electrónica MiPyME (FCE), percepciones, otras monedas, comprobantes clase M (ARCA los está reemplazando; ver 3.7), CAEA (modo contingencia).
6. Deutsch (el titular) tiene que hacer trámites en el portal de ARCA con su clave fiscal: crear un punto de venta para "web services", sacar el certificado digital de pruebas y el de producción, y habilitar el servicio de facturación electrónica. **La clave fiscal nunca se comparte ni se escribe en el sistema.** Se trabaja con un certificado y una clave privada.
7. KEI construye la app `apps/invoicing` dentro del sistema: comprobantes, numeración, cola de emisión con reintentos, almacenamiento cifrado del certificado, PDF con QR, mail, notas de crédito y alertas. Todo se prueba primero en el ambiente de pruebas (homologación) de ARCA.
8. Desde el 1/12/2026 ARCA rechaza las facturas que no informan la condición frente al IVA del receptor (RG 5616). El sistema siempre la manda (ver 3.6). **A VERIFICAR** la fecha exacta contra la resolución (ver fuentes en 3.6).
9. Estimación honesta: unas **190 a 250 horas** de desarrollo y pruebas para facturar (hasta unas 300 con padrón y contabilidad), más la espera de los trámites de Deutsch y de las respuestas del contador, que son lo que más puede demorar (sección 6).
10. La "regla de oro" se respeta por diseño: el sistema no emite nada real (producción) hasta que haya un interruptor doble apagado por defecto y un OK explícito del dueño del negocio (sección 3.5).

---

## 2. Qué tiene que hacer Deutsch (el titular)

Esta sección está escrita para que la siga una persona de Deutsch o su contador, sin saber de sistemas. Las "capturas" están descritas en palabras: lo que tendría que ver en pantalla.

> **Regla que no se negocia:** la clave fiscal es personal. No se la damos a KEI, no se pega en un mail ni en WhatsApp, y no se escribe en el sistema. Lo único que se comparte con KEI son dos archivos públicos: el pedido de certificado (`.csr`) y el certificado que devuelve ARCA (`.crt`). La **clave privada** (`.key`) nace dentro del sistema y no sale de ahí.

### 2.0 Antes de empezar: quién hace qué

- [ ] Definir **quién del lado de Deutsch hace los trámites**: el titular (o representante legal) o el contador. Tiene que ser alguien que entre a ARCA con clave fiscal **nivel 3 o superior** (ARCA lo pide para administrar certificados; **A VERIFICAR** el nivel exacto en la guía oficial: https://www.arca.gob.ar/ws/WSAA/WSAA.ObtenerCertificado.pdf).
- [ ] Si lo hace el contador: Deutsch tiene que **delegarle** en el servicio "Administrador de Relaciones de Clave Fiscal" los servicios que se mencionan abajo (guía oficial de delegación: https://www.arca.gob.ar/ws/WSAA/ADMINREL.DelegarWS.pdf). El contador entra con **su** clave, nunca con la de Deutsch.
- [ ] Con KEI no hace falta delegar nada. KEI trabaja solo con certificado + clave privada.
- [ ] Contestarle a KEI las **preguntas para el contador** de la sección 2.7 (condición de IVA, si hay percepciones, etc.).

### 2.1 Juntar los datos de la empresa

Estos datos se cargan en la pantalla "Datos de la empresa" del sistema (`CompanySettings`). Los comprobantes los leen de ahí; nunca se copian.

- [ ] **CUIT** (11 dígitos, sin guiones).
- [ ] **Razón social** exacta como figura en ARCA, y nombre de fantasía si lo usan.
- [ ] **Condición frente al IVA** del emisor: Responsable Inscripto, Monotributo o Exento. Definirla con el contador.
- [ ] **Personería** (persona humana o jurídica).
- [ ] **Domicilio fiscal** completo (calle, localidad, provincia, código postal) tal como está en ARCA: se imprime en la factura.
- [ ] **Fecha de inicio de actividades**.
- [ ] **Número de Ingresos Brutos** (o "Convenio Multilateral" con su número).
- [ ] **Email** y teléfono de contacto para el pie de la factura.
- [ ] El **logo** (ya está previsto en el sistema).

### 2.2 Crear el punto de venta para "Web Services"

Un punto de venta es el "talonario" de ARCA. **Hay que crear uno nuevo y exclusivo para el sistema.** Si usáramos el mismo que el contador (Tienda Manager) o que Contabilium, los números se pisarían y ARCA rechazaría por correlatividad.

1. Entrar a ARCA con clave fiscal: https://www.arca.gob.ar (botón "Acceso con clave fiscal"). Ingresar el CUIT y la clave. *Se ve el listado de servicios habilitados; si no aparece el que buscás, usá "Ver todos".*
2. Abrir el servicio **"Administración de puntos de venta y domicilios"** (a veces se llega desde "Comprobantes en línea"). Si el servicio no figura, hay que adherirlo antes desde el **Administrador de Relaciones de Clave Fiscal** ("Adherir servicio" → ARCA → Servicios interactivos). *Fuente de la ruta: guía oficial https://arca.gob.ar/guias/paso-a-paso/Guia-Como-emito-factura-electronica-y-punto-de-venta.pdf; los nombres de menú cambian con el tiempo: **A VERIFICAR** en pantalla.*
3. Elegir la opción **"A/B/M de puntos de venta"** y **"Agregar"**.
4. Completar:
   - **Número:** uno libre de 4 dígitos (el sistema acepta hasta 5). Anotarlo: se carga en el sistema. Ejemplo: 0005.
   - **Sistema:** para Responsable Inscripto, **"RECE para aplicativo y web services"**. Para Monotributista, "Factura electrónica - Monotributo - Webservices". *No elegir "Comprobantes en línea" ni "Factura en línea": esos son para la herramienta web de ARCA y no sirven para un sistema propio.* (Fuente: guías secundarias; la oficial es la de arriba. **A VERIFICAR** el texto exacto de la opción en pantalla.)
   - **Domicilio:** el fiscal (o el de la sucursal que corresponda).
5. Guardar. *Debería aparecer en el listado de puntos de venta con el sistema elegido.*
- [ ] **Entregarle a KEI solo el número** del punto de venta.
- [ ] Anotar que en homologación (pruebas) **no hace falta crear un punto de venta real**: ARCA acepta un punto de venta de prueba. **A VERIFICAR** cómo se habilita el punto de venta de homologación para el CUIT (en el manual WSFEv1 se consulta con `FEParamGetPtosVenta` una vez que el certificado de prueba quedó asociado al servicio).

### 2.3 Certificado digital de HOMOLOGACIÓN (pruebas)

El certificado de pruebas es independiente del de producción. **No sirve para producción y el de producción no sirve para pruebas** (fuente: https://www.arca.gob.ar/ws/documentacion/certificados.asp).

Quién lo hace: **una persona humana** con clave fiscal (ARCA no deja usar la clave de una persona jurídica en este autoservicio; la persona después actúa en nombre del CUIT de la empresa).

1. KEI genera, **dentro del sistema**, la clave privada de pruebas y el pedido de certificado (`.csr`) con el CUIT de Deutsch (comando propuesto en 3.4). KEI le manda a Deutsch **solo el `.csr`** (un archivo de texto que empieza con `-----BEGIN CERTIFICATE REQUEST-----`; no tiene nada secreto).
2. Entrar a ARCA con clave fiscal y adherir el servicio **WSASS** ("Autoservicio de Acceso a APIs de Homologación") desde el **Administrador de Relaciones de Clave Fiscal**. Guía oficial: https://www.arca.gob.ar/ws/WSASS/WSASS_como_adherirse.pdf. *Se ve el servicio WSASS en la lista de "Servicios" una vez adherido.*
3. Abrir WSASS (manual: https://www.arca.gob.ar/ws/WSASS/html/index.html). Crear un **nuevo certificado**: pide un nombre (alias, ej. `sistema-deutsch-homo`) y subir/pegar el `.csr`.
4. Descargar el **certificado emitido (`.crt`)**.
5. En WSASS, **asociar** ese certificado al servicio **"wsfe"** (Facturación electrónica) para el CUIT de la empresa.
6. Mandarle el `.crt` a KEI.
- [ ] CSR entregado a Deutsch.
- [ ] WSASS adherido.
- [ ] Certificado de pruebas creado y descargado.
- [ ] Certificado asociado al servicio wsfe.
- [ ] `.crt` devuelto a KEI.

### 2.4 Certificado digital de PRODUCCIÓN

Se hace **solo cuando** las pruebas de la sección 5 pasaron. Guía oficial: https://www.arca.gob.ar/ws/WSAA/WSAA.ObtenerCertificado.pdf.

1. KEI genera otro par distinto (clave privada y `.csr` de producción) y le manda a Deutsch solo el `.csr`.
2. Entrar a ARCA con clave fiscal → servicio **"Administración de Certificados Digitales"** (si no figura, adherirlo en el Administrador de Relaciones). *Primero pide elegir "en nombre de quién" se opera: elegir el CUIT de la empresa.*
3. Botón **"Agregar alias"**: poner un nombre (ej. `sistema-deutsch`) y subir el `.csr`. *Queda un alias en la lista, que ARCA llama "computador fiscal".*
4. En el detalle del alias, **descargar el certificado (`.crt`)**.
5. Ir al **Administrador de Relaciones de Clave Fiscal** → **"Nueva relación"** → servicio: ARCA → WebServices → **"Facturación Electrónica"** (wsfe) → representante: elegir el **computador fiscal (el alias del paso 3)** → confirmar. *Debería aparecer la relación en la lista. La guía de delegación de web services es https://www.arca.gob.ar/ws/WSAA/ADMINREL.DelegarWS.pdf; **A VERIFICAR** el recorrido de menús, que cambia.*
6. Mandarle el `.crt` a KEI.
- [ ] CSR de producción entregado.
- [ ] Alias creado en "Administración de Certificados Digitales".
- [ ] `.crt` descargado.
- [ ] Relación creada con el servicio wsfe.
- [ ] Anotar la **fecha de vencimiento** del certificado. ARCA fija la vigencia al emitirlo (el documento oficial no da un plazo fijo; **A VERIFICAR** en pantalla, suele ser de un par de años). Hay que renovar antes (ver 4.4).

### 2.5 Servicio del padrón (opcional pero recomendado)

Sirve para que el sistema complete razón social, domicilio y condición de IVA al escribir un CUIT en la ficha del cliente (`apps/customers/padron.py`).

- [ ] Con el mismo procedimiento de 2.3/2.4 (en pruebas y producción), asociar el certificado al servicio **"Consulta de Constancia de Inscripción"** (`ws_sr_constancia_inscripcion`). El servicio "Alcance 5" está deprecado y lo reemplaza este (https://www.arca.gob.ar/ws/documentacion/catalogo.asp). "Alcance 4" y "Alcance 13" figuran vigentes.
- [ ] Es una relación aparte de la de wsfe: se hace una por servicio.

### 2.6 Qué NO hay que compartir (resumen)

| No compartir nunca | Sí se puede compartir |
|---|---|
| Clave fiscal (de nadie) | Número de punto de venta |
| Clave privada (`.key`) | Archivo `.csr` |
| Archivos `.pfx` o `.p12` con clave privada adentro | Archivo `.crt` (certificado público) |
| Capturas donde se vea la clave | CUIT y datos fiscales públicos |

Si alguien manda por error una clave fiscal o una clave privada por mail o chat: **cambiar la clave fiscal de inmediato** y, si fue la clave privada, revocar el certificado en ARCA y generar uno nuevo.

### 2.7 Preguntas para el contador (bloquean decisiones)

- [ ] ¿Deutsch es **Responsable Inscripto**, Monotributista o Exento? (define si se emite A/B o C).
- [ ] ¿Es **agente de percepción** de IVA o de Ingresos Brutos? Hoy figura que no; si es que sí, las percepciones entran en el alcance (RC-17).
- [ ] ¿Hay clientes **grandes empresas** que compren por montos que obliguen a la Factura de Crédito Electrónica MiPyME? Si no, se deja afuera.
- [ ] ¿Cuándo se factura una venta online: **al confirmarse el pago** (propuesta del plan) o al despachar?
- [ ] ¿El **envío** se factura como un renglón más al 21 %? ¿Los **cupones** de Tiendanube van como bonificación por renglón?
- [ ] ¿Cómo se pasa lo que factura el sistema al libro de IVA y a la contabilidad? (si el contador sigue llevándolo en otra herramienta, definir el export.)
- [ ] ¿Desde qué fecha el sistema empieza a facturar? ¿Qué se hace con los pedidos que el contador ya facturó desde Tienda Manager? (ver 4.9).
- [ ] ¿Vende algún producto **exento** o con alícuota distinta de 21 %? (el sistema soporta 0, 2,5, 5, 10,5, 21 y 27 %.)
- [ ] Ventas en **dólares**: si no hay, el sistema solo emite en pesos.

---

## 3. Qué hace KEI (desarrollo)

### 3.1 Qué hay hoy en el sistema (punto de partida)

Lo que se leyó del código y se reutiliza:

| Pieza | Dónde | Qué aporta / qué falta |
|---|---|---|
| Datos fiscales de la empresa | `apps/core/models.py` → `CompanySettings` (fila única, `get_company()`) | `legal_name`, `cuit` (sin validar), `vat_condition` (RI/MT/EX), `personeria`, `activity_start`, `iibb_number`, domicilio fiscal, `logo`. **Falta** el punto de venta, validación del CUIT (dígito verificador) y alta del certificado. |
| Fuente de verdad | `apps/core/models.py` → `DataSource` (tipo `invoice`), `apps/core/sources.py` | Por defecto "Contabilium". Hay que pasar a "Sistema" con OK explícito (ADR 0002, punto 7). |
| Documento de venta | `apps/sales/models.py` → `SalesDocument` (`DocType` ya prevé `invoice`, `credit_note`, `debit_note`; campos `fiscal` JSON, `invoice_number`, `invoiced_at`, `invoiced_in_contabilium`, `currency`, `subtotal`, `discount_total`, `shipping_total`, `tax_total`, `total`) | Los campos fiscales son reservas "a futuro". Las secuencias `sales_number_invoice_seq` etc. numeran **internamente**, no son numeración fiscal. |
| Líneas | `SalesLine`: `quantity`, `unit_price`, `discount`, `vat_rate` (21 por defecto), `line_total` | `line_total = cantidad × precio − descuento`. En canales normales el precio incluye IVA; en el canal `mayorista` el precio es **neto** y el IVA va aparte (`recalculate_totals`). Hay que respetar las dos formas. |
| Devoluciones | `SalesDocument(doc_type=return, related_document=pedido)` + `ReturnInfo`; `apps/sales/returns.py` calcula "lo que falta devolver" por línea | Hoy marca "ajustado en Contabilium" a mano. Con ARCA, genera la nota de crédito. |
| Presupuestos y remitos | `Quote`, `QuoteLine` (neto, IVA por línea, redondeo al centavo), `DeliveryNote` (remito X interno), `DocumentCounter` + `next_counter()` | Un remito X no es comprobante de ARCA. `DocumentCounter` (fila bloqueada con `select_for_update`) es el modelo a imitar, pero **la numeración fiscal siempre sale de ARCA**, no de un contador local (3.3). |
| Clientes | `apps/customers/models.py` → `Customer`: `tax_id_type` (CUIT/DNI/CF), `tax_id`, `vat_condition` (RI/MONOTRIBUTO/EXENTO/CF/NA), `personeria`, `billing_email`; reglas en `rules.py` (`check_document`) | Ya valida que RI y "no alcanzado" tengan CUIT, que persona jurídica tenga CUIT, y que el CUIT tenga 11 dígitos. **Falta** validar el dígito verificador y la consulta al padrón. |
| Padrón | `apps/customers/padron.py` + setting `ARCA_PADRON_BACKEND` | Ya hay un gancho: una función `(cuit) -> dict \| None` con `legal_name`, `trade_name`, `vat_condition`, `street`, `city`, `province`, `postal_code`. Hoy responde "no disponible". |
| Precios e IVA | `apps/pricing/models.py` → `PriceList.prices_include_vat`, `vat_rate` en variante/rentabilidad | La alícuota viaja en `SalesLine.vat_rate`; es la que se factura. |
| Credenciales | `apps/integrations/credentials.py` (Fernet con `FIELD_ENCRYPTION_KEY`, admite rotación con varias claves) | Reutilizar `encrypt`/`decrypt`. `ChannelCredential` exige un `Channel`, así que ARCA necesita su propia tabla. |
| Regla de oro | `apps/integrations/guard.py`: `ensure_write_allowed` con dos llaves (`ALLOW_CHANNEL_WRITES` del servidor + interruptor del panel) y auditoría de lo bloqueado | ARCA no es un canal, pero se copia el patrón (3.5). |
| Cola | `procrastinate` con `@app.periodic` y `queueing_lock` (`apps/sales/tasks.py`) | Se usa para la cola de emisión. |
| Alertas / auditoría / errores amigables | `apps/alerts`, `apps/audit.services.record(...)`, `apps/integrations/errors.py` (`friendly()`) | Se reutilizan para avisos y para traducir errores de ARCA. |
| PDF | `apps/sales/pdf.py` (reportlab, ORIGINAL y DUPLICADO) | Se hace `apps/invoicing/pdf.py` con el mismo estilo. reportlab trae generador de QR (`reportlab.graphics.barcode.qr`), no hace falta librería nueva. |
| Contabilidad | `apps/accounting` (`post_event`, asientos por eventos, `ACCOUNTING_ENABLED`) | La factura emitida publica un evento; no se importan modelos de otras apps (ADR 0002, punto 8). |

### 3.2 Arquitectura propuesta: `apps/invoicing`

Estructura:

```
apps/invoicing/
  models.py          # PointOfSale, Comprobante, ComprobanteLine, ComprobanteTax, ArcaCredential, ArcaTicket, InvoicingSettings
  arca/
    wsaa.py          # firma del pedido de acceso (CMS), LoginCms, cache del ticket
    wsfe.py          # FEDummy, FECompUltimoAutorizado, FECAESolicitar, FECompConsultar, FEParamGet*
    padron.py        # ws_sr_constancia_inscripcion (se engancha en ARCA_PADRON_BACKEND)
    soap.py          # armado/lectura de los XML (httpx + lxml; ver decisión abajo)
    errors.py        # tabla código de ARCA -> mensaje claro
  rules.py           # qué tipo de comprobante corresponde; reglas por condición de IVA
  calc.py            # neto/IVA por alícuota, redondeos, prorrateo de descuentos
  services.py        # preparar, emitir, recuperar, anular (NC)
  tasks.py           # cola procrastinate (emitir, reintentar, recuperar, vigilar vencimientos)
  pdf.py, qr.py      # comprobante en PDF y QR
  views.py, urls.py  # listado, detalle, botón "Facturar", reimpresión, estado de ARCA
  management/commands/arca_generar_csr.py, arca_cargar_certificado.py, arca_probar.py
```

**Decisiones de diseño (para un ADR 0003 cuando se aprueben):**

1. **El comprobante fiscal es su propio modelo (`Comprobante`)**, enlazado al pedido o a la devolución. `SalesDocument.invoice_number`, `invoiced_at` y `fiscal` quedan como copia de lectura rápida que escribe `services.py` al autorizar. Así no se mezclan la numeración interna (`sales_number_invoice_seq`) y la fiscal. Alternativa descartada: usar `SalesDocument` de tipo `invoice` como comprobante; complica porque ARCA exige reglas propias (CAE, número por punto de venta y tipo). **A decidir con el equipo.**
2. **Un comprobante nunca se edita.** Si cambia algo, se emite una NC y, si corresponde, una factura nueva (4.7).
3. **El cliente SOAP se escribe a mano con `httpx` (ya es dependencia) y `lxml`**, en vez de sumar `zeep`. Son pocos métodos y el XML es chico; evita una dependencia pesada. Alternativa: `zeep` o la librería abierta PyAfipWs (referencia, no dependencia; **A VERIFICAR** licencia y mantenimiento antes de usarla). La firma CMS (PKCS#7) se hace con `cryptography` (ya está en `pyproject.toml`); **A VERIFICAR en homologación** que el formato que genera (DER, contenido incluido, sin atributos firmados extra) lo acepte el WSAA.
4. **Un modelo de ambiente explícito:** cada `Comprobante` guarda `environment` (`homologacion` o `produccion`). Nunca se mezclan numeraciones ni se muestran juntos en los listados de producción.
5. **Todo lo que pega contra ARCA va por la cola y en un solo lugar (`wsfe.py`)**, nada de llamadas desde las vistas.

### 3.3 Modelos (resumen de campos)

- **`PointOfSale`**: `number` (1 a 99999), `environment`, `description`, `is_active`, `emits` (tipos habilitados), `last_synced_number` por tipo (solo para monitoreo). Reemplaza el `point_of_sale = 1` que hoy lleva el remito X; el remito X sigue siendo interno y con su propia numeración.
- **`InvoicingSettings`** (fila única): `mode` (off, homologacion, produccion), `emission_enabled` (el interruptor de panel), `auto_invoice_on_payment`, `send_email`, `cutover_date` (fecha desde la que el sistema factura; lo anterior se considera facturado afuera), `consumer_id_threshold` (monto desde el que se identifica al consumidor final; hoy $10.000.000, ver 3.6), `last_dummy_ok_at`.
- **`ArcaCredential`**: `environment`, `private_key_encrypted`, `certificate_pem`, `not_after` (fecha de vencimiento, leída del propio certificado), `alias`, `uploaded_by`. La clave privada se cifra con `apps.integrations.credentials.encrypt` (Fernet). La clave de cifrado vive en `FIELD_ENCRYPTION_KEY` (variable de entorno, nunca en la base).
- **`ArcaTicket`**: `environment`, `service` (`wsfe`, `ws_sr_constancia_inscripcion`), `token_encrypted`, `sign_encrypted`, `expires_at`. El ticket se guarda en la base (no solo en memoria) para que todos los procesos compartan el mismo y no se pida uno nuevo con otro vigente (ver 3.5).
- **`Comprobante`**:
  - identidad: `environment`, `point_of_sale`, `cbte_tipo`, `number` (nulo hasta que ARCA lo autoriza), `kind` (factura, nota de crédito, nota de débito), `order` (FK a `SalesDocument`), `return_document` (FK opcional a la devolución), `associated` (FK al comprobante original en NC/ND).
  - receptor (**copia congelada** de la ficha del cliente al emitir): nombre, `doc_tipo`, `doc_nro`, `cond_iva_receptor_id`, domicilio.
  - importes: `imp_total`, `imp_tot_conc`, `imp_neto`, `imp_op_ex`, `imp_iva`, `imp_trib`, `currency`, `mon_cotiz`.
  - fecha: `cbte_fch`, `concepto` (1), `fch_vto_pago` (opcional).
  - resultado de ARCA: `status`, `cae`, `cae_vto`, `observations` (lista de código y mensaje), `errors`, `raw_request` y `raw_response` (XML completos, para auditoría y soporte; **sin** token ni firma).
  - control: `idempotency_key` (único, ver 3.5), `attempts`, `next_attempt_at`, `last_error`, `created_by`, `created_at`, `authorized_at`.
- **`ComprobanteLine`**: `sku`, `description`, `quantity`, `unit_net`, `discount`, `vat_rate`, `net`, `vat`, `order_line` (FK a `SalesLine`), para poder armar la NC parcial.
- **`ComprobanteTax`**: una fila por alícuota (`alic_id`, `base_imp`, `importe`), tal como se manda en `Iva.AlicIva`.

Estados de `Comprobante`: `borrador` → `en_cola` → `enviando` → `autorizado` (con CAE) o `rechazado` (ARCA dijo que no) o `incierto` (se cortó la respuesta y no sabemos si salió; ver 4.2) → `anulado` (cuando hay NC total, solo como marca de lectura).

**Numeración:** no se usa un contador local. Justo antes de pedir el CAE, con un candado por (punto de venta, tipo), se llama a `FECompUltimoAutorizado(PtoVta, CbteTipo)` y se pide `último + 1`. Es la regla de ARCA (código 10016: el número debe ser el último informado más 1; la fecha del comprobante no puede ser anterior a la del último emitido). Fuente: manual WSFEv1, https://www.arca.gob.ar/ws/documentacion/manuales/manual-desarrollador-ARCA-COMPG.pdf (secciones de validaciones y errores). El candado en Postgres es un `pg_advisory_xact_lock` por (punto de venta, tipo) o `select_for_update` sobre una fila de `PointOfSale`, igual que ya hace `next_counter` con `DocumentCounter`. El número se guarda **solo cuando ARCA contesta con CAE**; si algo falla antes, no queda un hueco en nuestro sistema.

### 3.4 Certificado y clave privada: alta y almacenamiento seguro

1. Comando `arca_generar_csr --ambiente homologacion|produccion`: genera una clave RSA de 2048 bits **dentro del servidor**, la cifra con Fernet y la guarda en `ArcaCredential`; escribe en pantalla (y en un archivo temporal) **solo el `.csr`**, con el CUIT y la razón social tomados de `CompanySettings`. El formato del subject del CSR y la longitud de clave los define la guía oficial: https://www.arca.gob.ar/ws/WSAA/WSAA.ObtenerCertificado.pdf (sección "Generación de Solicitud de Certificado utilizando OpenSSL"; el texto de los comandos no se pudo extraer del PDF, **A VERIFICAR** el subject exacto; el modelo habitual es `/C=AR/O=<empresa>/CN=<alias>/serialNumber=CUIT <cuit>`).
2. Deutsch sube el `.csr` en ARCA (2.3 / 2.4) y devuelve el `.crt`.
3. Comando `arca_cargar_certificado --ambiente ... archivo.crt`: verifica que el certificado corresponda a la clave guardada (misma clave pública), lee `not_after` y lo guarda.
4. La clave privada **nunca** se muestra, no se registra en logs ni en Sentry (agregar filtro), no se exporta en backups sin cifrar y no se incluye en `raw_request`. Si cambia `FIELD_ENCRYPTION_KEY`, `decrypt()` ya trata el dato como "sin credenciales" y hay que recargar (el mecanismo existe y es el mismo).
5. Pantalla "Facturación ARCA" (solo administradores, con verificación en dos pasos como ya exige el sistema): muestra ambiente, punto de venta, **fecha de vencimiento del certificado**, resultado del último `FEDummy` y un botón "Probar conexión" (solo lectura: `FEDummy` y consulta del último número). No muestra ni descarga claves.

### 3.5 Conexión, seguridad y la regla de oro

**WSAA (token).** El sistema arma un pedido de acceso (XML con `uniqueId`, `generationTime`, `expirationTime` y `service`), lo **firma** con el certificado y la clave privada (CMS/PKCS#7), lo manda en base64 a `LoginCms` y recibe `token` y `sign`. URLs: homologación `https://wsaahomo.afip.gov.ar/ws/services/LoginCms`, producción `https://wsaa.afip.gov.ar/ws/services/LoginCms` (fuente oficial: https://www.arca.gob.ar/ws/documentacion/wsaa.asp). Para wsfe el servicio se llama `wsfe` (manual WSFEv1, sección Autenticación).

- **Duración y cache.** El ticket dura unas 12 horas (fuente secundaria: https://yo-facturo.com/dev/arca/wsaa-explicado/; la especificación oficial es "Especificación Técnica del WSAA v1.2.2" enlazada en la página de WSAA; **A VERIFICAR** el plazo exacto en ella). Se guarda en `ArcaTicket` y se **reutiliza** hasta unos minutos antes de vencer. Pedir uno nuevo con otro vigente hace que ARCA conteste con un error (en la práctica "el CEE ya posee un TA válido"; **A VERIFICAR** el texto exacto en homologación), por eso se renueva bajo un candado y con un solo proceso a la vez.
- **Si el ticket falla en una llamada a WSFE**, se descarta y se pide uno solo una vez; si vuelve a fallar, es un problema de delegación o de certificado (ver errores en 3.9).

**WSFEv1.** Homologación `https://wswhomo.afip.gov.ar/wsfev1/service.asmx` (WSDL con `?WSDL`), producción `https://servicios1.afip.gov.ar/wsfev1/service.asmx` (manual WSFEv1 v4.8, revisión del 01/12/2026, sección "Dirección URL": https://www.arca.gob.ar/ws/documentacion/manuales/manual-desarrollador-ARCA-COMPG.pdf). Los dominios siguen siendo `afip.gov.ar` en el manual. Las URLs van en variables de entorno (`ARCA_WSFE_URL`, `ARCA_WSAA_URL`), nunca fijas en el código, por si ARCA las migra.

**Reloj del servidor.** El pedido de acceso lleva fecha y hora; si el reloj del servidor está corrido, ARCA lo rechaza. El servidor debe tener sincronización horaria (NTP) y el sistema usa hora de Argentina para la fecha del comprobante (`TIME_ZONE = America/Argentina/Buenos_Aires` ya está en `config/settings/base.py`), no UTC. **A VERIFICAR** la tolerancia exacta de ARCA con el reloj.

**Interruptor y regla de oro.** Se copia el patrón de `apps/integrations/guard.py` con **tres llaves** para emitir en producción:

| Llave | Dónde | Por defecto |
|---|---|---|
| 1. `ARCA_MODE` (`off` / `homologacion` / `produccion`) | variable de entorno del servidor | `off` |
| 2. `InvoicingSettings.emission_enabled` | interruptor del panel, auditado (`audit.record`) | apagado |
| 3. `DataSource` de `invoice` = "Sistema" | `apps/core/sources.py`, solo con el permiso `change_source_of_truth` | "Contabilium" |

- Homologación necesita 1 y 2; producción necesita 1, 2 y 3, y además un **OK explícito del dueño del negocio** (ADR 0002, punto 7). Una función `ensure_emission_allowed(environment)` hace de guardia: si falta una llave, registra `invoicing.emission_blocked` en auditoría y levanta una excepción, igual que `WriteBlocked`.
- Los métodos **de solo lectura** (`FEDummy`, `FECompUltimoAutorizado`, `FECompConsultar`, `FEParamGet*`, padrón) no necesitan las llaves de emisión: sirven para probar sin riesgo. **El único método que escribe en ARCA es `FECAESolicitar`**, y solo se llama desde `services.emit()` después de la guardia.
- En homologación, todo PDF lleva marca de agua "SIN VALIDEZ FISCAL – PRUEBA" y no se envía por mail al cliente real (se manda a una casilla de prueba).
- Los tests nunca llaman a ARCA: se simulan las respuestas con `respx` (ya está en el grupo de desarrollo) y XML de ejemplo del manual.

### 3.6 Reglas de negocio: qué tipo de comprobante y qué datos

**Tipo de comprobante** (emisor Responsable Inscripto; fuente de las clases por condición del receptor: RG 5616, https://www.argentina.gob.ar/normativa/nacional/norma-407369/texto y método `FEParamGetCondicionIvaReceptor` del manual):

| Cliente en el sistema (`Customer.vat_condition`) | Factura | Nota de crédito | Nota de débito | `DocTipo` | `CondicionIVAReceptorId` |
|---|---|---|---|---|---|
| Responsable inscripto (`RI`) | A (1) | A (3) | A (2) | 80 (CUIT) | 1 |
| Monotributo (`MONOTRIBUTO`) | A (1) | A (3) | A (2) | 80 | 6 |
| Consumidor final (`CF`) | B (6) | B (8) | B (7) | 96 (DNI) o 99 sin identificar (con `DocNro` 0); 80 si dio CUIT | 5 |
| Exento (`EXENTO`) | B (6) | B (8) | B (7) | 80 | 4 |
| IVA no alcanzado (`NA`) | B (6) | B (8) | B (7) | 80 | 15 |
| Emisor Monotributista (cualquier cliente) | C (11) | C (13) | C (12) | según cliente | según cliente |

Los códigos de `CondicionIVAReceptorId` son los de la tabla de ARCA (1 Responsable Inscripto, 4 Exento, 5 Consumidor Final, 6 Monotributo, 7 No categorizado, 8 y 9 exterior, 10 Ley 19.640, 13 Monotributista Social, 15 IVA No Alcanzado, 16 Monotributo Trabajador Independiente Promovido). **El sistema no los copia de memoria: se baja la tabla con `FEParamGetCondicionIvaReceptor` y se verifica contra ella en la primera prueba de homologación** (el manual 4.1 modificó ese método por el reemplazo de la clase M; **A VERIFICAR** que no haya cambiado ningún código ni qué clases admite cada uno).

- **Condición del receptor obligatoria.** El manual WSFEv1 (historial de versiones) dice que desde abril de 2025 se podía mandar de forma opcional "hasta tanto entre en vigencia su obligatoriedad reglamentada por la RG 5616, en cuyo momento pasará a rechazar la emisión de comprobantes sin este dato", y los códigos 10245/10246 ("obligatorio según la Resolución General N° 5616") se ajustaron en la versión 4.8 del 01/12/2026. Varias fuentes secundarias fijan el rechazo desde el **1/12/2026** (https://www.iprofesional.com/impuestos/464104-nuevo-requisito-arca-puede-trabar-emision-facturas; https://siap.blogdelcontador.com.ar/novedades/arca-rechazara-facturas-sin-condicion-iva-receptor-diciembre-2026/). **A VERIFICAR** la fecha exacta en la RG; para el sistema da igual: **siempre se manda**.
- **Condición inválida para la clase** (ARCA, error 10243) y **valor no permitido** (10242): el sistema lo frena antes de llamar a ARCA con un mensaje claro (3.9).
- **Cliente RI o Monotributo sin CUIT, o CUIT con 11 dígitos pero inválido:** no se factura A (la regla `check_document` ya lo impide en la ficha; se vuelve a chequear al emitir).
- **Cliente sin ficha (pedido sin `customer`)** o "CF sin identificar": Factura B con `DocTipo` 99 y `DocNro` 0 mientras el total esté por debajo del tope.
- **Tope de identificación del consumidor final:** desde **$10.000.000** hay que identificar al comprador con CUIT, CUIL, CDI o DNI (RG 5700/2025: https://biblioteca.afip.gob.ar/dcp/REAG09005700_2025_05_26; el monto no se actualiza más por IPC según https://www.iprofesional.com/impuestos/446496-desde-que-valor-se-debe-identificar-consumidor-final). El manual remite a un monto "según RG4444" (códigos 10014 y 10015), así que el valor sale de una **configuración** (`consumer_id_threshold`), no de una constante en el código. **A VERIFICAR** el monto vigente antes de la salida a producción y cada vez que ARCA publique una resolución nueva.
- **CUIT informado en una B:** ARCA lo verifica contra el padrón (10015). Un CUIT inactivo o inexistente rechaza la factura (10247, 10238), salvo en notas de crédito (10247 no aplica a NC).
- **Factura M (51-53):** el manual 4.1 menciona "adecuaciones para el reemplazo de comprobantes clase M". Este sistema **no emite M**; a un RI siempre le emite A. **A VERIFICAR** con el contador si algún cliente depende de M.
- **Transparencia fiscal (Ley 27.743, RG 5614/2024):** en facturas a consumidor final el PDF lleva, abajo a la izquierda, el título "Régimen de Transparencia Fiscal al Consumidor (Ley 27.743)" con "IVA Contenido" y "Otros Impuestos Nacionales Indirectos". Obligatorio desde el 1/4/2025 para quienes no son empresas grandes (https://www.argentina.gob.ar/normativa/nacional/norma-407183/texto). La resolución no da fórmula; para una B de un RI, IVA contenido = IVA de la factura; "Otros impuestos nacionales indirectos" = 0. **A VERIFICAR con el contador** el valor de "otros impuestos".
- **Moneda:** pesos (`PES`, cotización 1). Un pedido en USD (`currency = "USD"`) se **bloquea** con un mensaje claro hasta que se haga multimoneda (RC-17). Fuente de los códigos de moneda: método `FEParamGetTiposMonedas` del manual.
- **Concepto:** siempre 1 (productos). Con 2 o 3 (servicios) ARCA exige fechas de servicio y vencimiento de pago (10049). Si Deutsch alguna vez factura servicios, se agrega después.
- **Envío:** el envío cobrado al cliente va como un renglón más con la misma alícuota que fije el contador (propuesta: 21 %). **A VERIFICAR** con el contador.

### 3.7 Cálculo de importes: IVA por alícuota y redondeos

**Reglas de ARCA que condicionan el cálculo** (manual WSFEv1, validaciones 10048 y 10051):

- `ImpTotal = ImpTotConc + ImpNeto + ImpOpEx + ImpTrib + ImpIVA`, con margen de error de **0,01** (o 0,01 % relativo).
- El importe de cada `AlicIva` tiene que corresponder a su base y alícuota, con margen de 0,01. **Una sola entrada por alícuota.**
- ARCA redondea con Round Half Even (el sistema hoy redondea con `ROUND_HALF_UP`; no importa porque nosotros mandamos importes ya redondeados a dos decimales).
- Clase C: sin `Iva`; `ImpTotal = ImpNeto + ImpTrib`.

**Método propuesto (`calc.py`)**, que cierra a un centavo con lo que el cliente pagó (es la recomendación ya escrita en `docs/contabilium/01-facturacion.md` 5.2, decisión 11.6, **a confirmar con el contador**):

1. Armar renglones: cada `SalesLine` (cantidad, precio, `discount`, `vat_rate`), más el envío como renglón, más los descuentos a nivel documento (`discount_total`) **prorrateados** entre los renglones por el método del mayor resto, para que sumen exacto.
2. **Canales con IVA incluido** (todos menos `mayorista`): el importe de cada renglón es "bruto" (con IVA). Se agrupa por alícuota: `bruto_grupo = Σ bruto de renglones`; `neto_grupo = round2(bruto_grupo / (1 + alícuota))`; `iva_grupo = bruto_grupo − neto_grupo`. Así el total de la factura **es exactamente lo cobrado** y el IVA de cada grupo queda dentro de la tolerancia de 0,01 de ARCA. Ejemplo: un renglón de $999 al 21 %: neto 825,62; IVA 173,38; total 999,00.
3. **Canal `mayorista`:** el precio es neto. `neto_grupo = Σ line_total`; `iva_grupo = round2(neto_grupo × alícuota)`, que es lo que ya hace `recalculate_totals` pero **por línea**; para la factura se calcula **por alícuota** y se compara con `SalesDocument.tax_total`; si difieren, gana el cálculo por alícuota y se deja una nota de auditoría (ver 4.7).
4. **Importante, mayorista:** `discount_total` en ese canal es el **saldo a favor aplicado** (un medio de pago), no un descuento comercial. No debe reducir la factura. Los otros canales usan `discount_total` como descuento real (cupón). **A VERIFICAR** con casos reales de Tiendanube y de Mercado Libre antes de la salida.
5. Alícuotas permitidas y su código en `AlicIva.Id`: 0 % → 3, 2,5 % → 9, 5 % → 8, 10,5 % → 4, 21 % → 5, 27 % → 6 (manual WSFEv1, método `FEParamGetTiposIva`; se baja la tabla en homologación y se compara). Coinciden con `VAT_RATES` de `apps/sales/quotes.py`.
6. `ImpTotConc` (no gravado) y `ImpOpEx` (exento) quedan en 0 en la primera etapa; un renglón con alícuota 0 % va como `AlicIva` Id 3 con su base. **A VERIFICAR** con el contador si algún producto es "no gravado" o "exento" (cambia cómo se informa).
7. `ImpTrib` = 0 y sin arreglo `Tributos` (sin percepciones). Si `ImpTrib` > 0, el arreglo es obligatorio.
8. Los tests usan los ejemplos numéricos del plan: 2 remeras a $12.100 con 21 % y 10 % de bonificación → neto 18.000, IVA 3.780, total 21.780; más una línea de $1.105 al 10,5 % → total 22.885 con dos `AlicIva` (`docs/contabilium/01-facturacion.md` 5.2).

### 3.8 Mapeo de campos del sistema a `FECAESolicitar`

Fuente: manual WSFEv1 v4.8, método `FECAESolicitar`, https://www.arca.gob.ar/ws/documentacion/manuales/manual-desarrollador-ARCA-COMPG.pdf. Cantidad de comprobantes por pedido: siempre 1 (más simple de recuperar).

| Campo de ARCA | Sale de | Notas |
|---|---|---|
| `Auth.Token`, `Auth.Sign` | `ArcaTicket` (cache WSAA) | Nunca se registran en logs. |
| `Auth.Cuit` | `CompanySettings.cuit` | 11 dígitos, sin guiones. |
| `FeCabReq.CantReg` | 1 | |
| `FeCabReq.PtoVta` | `PointOfSale.number` | Hasta 5 dígitos. |
| `FeCabReq.CbteTipo` | `rules.cbte_tipo(emisor, cliente, kind)` | Tabla 3.6. |
| `Concepto` | 1 | Productos. |
| `DocTipo` | `Customer.tax_id_type` | CUIT → 80; DNI → 96; CF o sin cliente → 99. (CUIL 86 si se agrega a la ficha.) |
| `DocNro` | `Customer.tax_id` (solo dígitos) | 0 cuando `DocTipo` = 99. |
| `CbteDesde` = `CbteHasta` | `FECompUltimoAutorizado + 1` | Se calcula dentro del candado. |
| `CbteFch` | fecha de emisión, hora Argentina, `aaaammdd` | Entre 5 días antes y 5 después de hoy y dentro del mes de presentación (concepto 1) (error 10016). Se usa **la fecha de hoy**, no la del pedido. |
| `ImpTotal` | `Comprobante.imp_total` | Ver 3.7. |
| `ImpTotConc` | 0 | |
| `ImpNeto` | Σ `neto_grupo` | |
| `ImpOpEx` | 0 | |
| `ImpIVA` | Σ `iva_grupo` | Igual a la suma de `AlicIva.Importe`. |
| `ImpTrib` | 0 | |
| `FchServDesde`, `FchServHasta`, `FchVtoPago` | no se envían | Solo concepto 2 o 3. `FchVtoPago` es opcional con concepto 1; **A VERIFICAR** si conviene mandar el vencimiento del cobro para cuenta corriente (`Customer.due_days`, `CompanySettings.default_due_days`). |
| `MonId` | `SalesDocument.currency` → `PES` | Solo pesos. |
| `MonCotiz` | 1 | |
| `CanMisMonExt` | no se envía | Solo moneda extranjera. |
| `CondicionIVAReceptorId` | `Customer.vat_condition` | Ver tabla 3.6. Siempre. |
| `CbtesAsoc` (Tipo, PtoVta, Nro, Cuit, CbteFch) | comprobante original (`Comprobante.associated`) | **Obligatorio en NC y ND** (o `PeriodoAsoc`, error 10197). Una NC asocia facturas del mismo grupo (la 3 asocia 1, 2 o 3, etc., error 10040). El `Cuit` es el del emisor. |
| `Tributos` | no se envía | Percepciones: fuera de alcance (RC-17). |
| `Iva.AlicIva` (Id, BaseImp, Importe) | `ComprobanteTax` | Una por alícuota. En clase C no se envía. |
| `Opcionales`, `Compradores`, `Actividades` | no se envían | `Opcionales` solo FCE y casos especiales. |
| `PeriodoAsoc` | no se envía | Alternativa a `CbtesAsoc`, no se usa. |

**Respuesta (`FECAESolicitarResponse`) a campos del sistema:**

| De ARCA | A |
|---|---|
| `Resultado` (A aprobado, R rechazado, P parcial) | `Comprobante.status` (`autorizado` o `rechazado`) |
| `CAE` (14 dígitos), `CAEFchVto` | `Comprobante.cae`, `cae_vto` |
| `Observaciones` (Code, Msg) | `Comprobante.observations` (un aprobado puede traer observaciones) |
| `Errors`, `Events` | `Comprobante.errors`, `last_error`; se muestra el mensaje amigable (3.9) |
| número usado (`CbteDesde`) | `Comprobante.number` y, para lectura, `SalesDocument.invoice_number` (formato `0005-00000123`) |

**QR** (`qr.py`; especificación oficial https://www.arca.gob.ar/fe/qr/documentos/QRespecificaciones.pdf): el texto del QR es `https://www.arca.gob.ar/fe/qr/?p=` + base64 del JSON `{"ver":1,"fecha":"AAAA-MM-DD","cuit":<emisor>,"ptoVta":<n>,"tipoCmp":<n>,"nroCmp":<n>,"importe":<total>,"moneda":"PES","ctz":1,"tipoDocRec":<n>,"nroDocRec":<n>,"tipoCodAut":"E","codAut":<CAE>}`. `tipoDocRec` y `nroDocRec` van "de corresponder" (se omiten si no se identificó al receptor); `tipoCodAut` es "E" para CAE. El QR se imprime en el pie del PDF.

### 3.9 Cola de emisión, reintentos e idempotencia

- **Disparadores:** (a) botón "Facturar" en el pedido, (b) automático al confirmarse el pago de un pedido (`InvoicingSettings.auto_invoice_on_payment`), pendiente de la respuesta del contador, (c) NC al registrar una devolución o cancelar un pedido ya facturado. Se facturan **solo pedidos que no sean históricos** (`is_historical = False`), de fecha posterior a `cutover_date`, y que no estén en reclamo.
- **Idempotencia.** `idempotency_key = f"{environment}:{order_id}:{kind}:{versión}"` con restricción única en la base: dos eventos de "pagado" del mismo pedido producen **un** comprobante. El `queueing_lock` de procrastinate por pedido evita dos tareas simultáneas.
- **Un solo emisor a la vez por (punto de venta, tipo).** Cola `invoicing` con un solo worker, más el candado de la base. La correlatividad es obligatoria: si un comprobante falla, los siguientes del mismo bloque también (manual, "Operatoria ante errores").
- **Reintentos:** errores de red o timeouts → reintento con espera creciente (por ejemplo 1, 5, 15, 60 minutos; hasta 24 h) y alerta si pasa una hora sin CAE. **Rechazos de ARCA (R)** no se reintentan solos: quedan `rechazado` con el mensaje claro para que alguien corrija el dato y use "Reintentar".
- **Recuperación ante cortes (muy importante).** Si el pedido se envió y no hubo respuesta, el comprobante queda `incierto`. Antes de reintentar se llama a `FECompUltimoAutorizado` y a `FECompConsultar(tipo, pto, nro)`: si ese número ya está autorizado **y coincide** en importe, documento y fecha con el nuestro, se adopta su CAE (no se pide otro); si no está, el número sigue libre y se reintenta. Es el procedimiento del manual ("Operatoria con errores de comunicación"). Una factura autorizada que no coincide con la nuestra dispara una alerta crítica (alguien más emitió en ese punto de venta).
- **Estado de ARCA:** una tarea periódica llama a `FEDummy` cada pocos minutos, guarda el resultado y muestra un cartel en el panel ("ARCA no responde: las facturas quedan en cola y se emiten solas cuando vuelva").
- **Mensajes para el usuario, sin jerga.** `arca/errors.py` traduce códigos a frases, en el estilo de `apps/integrations/errors.py`. El detalle técnico queda en el comprobante para KEI. Ejemplos (códigos de https://www.arca.gob.ar/ws/documentacion/manuales/manual-desarrollador-ARCA-COMPG.pdf):

| Código ARCA | Qué quiere decir | Mensaje al usuario |
|---|---|---|
| 10016 | número o fecha fuera de secuencia | "ARCA tenía otro número esperado. El sistema lo recalculó; si se repite, avisá a Kei Software." (se auto-corrige: se vuelve a pedir `UltimoAutorizado`) |
| 10015 | documento del receptor inválido o faltante para el monto | "Falta o está mal el DNI/CUIT del cliente. Completalo en su ficha." |
| 10238 / 10247 | CUIT receptor inexistente o inactivo | "ARCA no reconoce ese CUIT (no existe o está dado de baja). Revisalo en la ficha del cliente." |
| 10242 / 10243 / 10245 / 10246 | condición de IVA del receptor inválida, no permitida para la clase u omitida | "La condición de IVA del cliente no coincide con el tipo de factura. Revisá la ficha del cliente." |
| 10048 / 10051 | sumas o IVA que no cierran | "Los importes no cierran por centavos. Avisá a Kei Software (el detalle quedó guardado)." (error del sistema, no del usuario) |
| 10040 / 10197 | falta o no corresponde el comprobante asociado en NC/ND | "La nota de crédito tiene que referirse a una factura emitida." |
| 600 (WSAA, "ValidacionDeToken") | el certificado no está asociado al CUIT o falta la relación con wsfe | "ARCA no reconoce al sistema todavía. Falta terminar la autorización en ARCA (relación con el servicio de facturación). Avisá a quien hizo el trámite." (comportamiento descripto en https://yo-facturo.com/dev/arca/ ; **A VERIFICAR** código y texto) |
| certificado vencido o inválido (WSAA) | | "El certificado digital venció. Hay que renovarlo (ver Facturación ARCA)." |
| timeout o 5xx | ARCA caída | "ARCA no responde en este momento. El sistema reintenta solo." |

### 3.10 PDF con QR, envío por mail y reimpresión

- PDF con la marca de Deutsch (`get_company()`): razón social, domicilio fiscal, CUIT, Ingresos Brutos, inicio de actividades y condición frente al IVA del emisor; letra y código del tipo ("FACTURA B — Cód. 006"); punto de venta y número (`0005-00000123`); fecha; datos del receptor (nombre, documento, condición de IVA, domicilio); renglones con cantidad, precio unitario, bonificación, alícuota y subtotal; en A el IVA discriminado, en B el precio final con IVA incluido; **CAE y fecha de vencimiento del CAE**; **QR**; en B a consumidor final, el bloque de transparencia fiscal (3.6). Referencias: datos obligatorios en el comprobante (RG 1415 y RG 4291, citadas en el manual) y la especificación del QR (3.8).
- ORIGINAL y DUPLICADO, igual que el remito (`apps/sales/pdf.py`).
- Descarga desde el pedido, reimpresión de un rango de fechas en un solo PDF, y adjunto automático por mail al `billing_email` (si no hay, al `email`) con el sistema de mail existente (`DEFAULT_FROM_EMAIL`, `STORE_EMAILS_ENABLED`). Se registra cuándo se envió y a quién; reenvío manual.
- Pendiente de decisión: subir la factura a Mercado Libre si el canal lo admite (RC-06).

### 3.11 Notas de crédito y de débito

- **Anulación total:** cuando se cancela un pedido ya facturado (o se pide anular), se emite una **NC por el total**, con `CbtesAsoc` apuntando a la factura. La NC hereda la **clase** de la factura (A con A, B con B) y repite alícuotas, netos y renglones **de la factura original**, no de los precios de hoy.
- **Devolución parcial:** `apps/sales/returns.py` ya sabe qué línea y cuántas unidades se devolvieron (`remaining_to_return`). La NC se arma solo por esas unidades, con el mismo precio unitario y la misma alícuota con que se facturó, y su IVA proporcional. Una devolución recibida y ajustada genera la NC en lugar de marcar "ajustado en Contabilium" (RC-06).
- **Tope:** la suma de las NC de una factura no puede superar lo facturado, ni a nivel total ni por renglón. Se controla antes de llamar a ARCA.
- **ND:** para diferencias de precio o recargos (por ejemplo envío mal calculado). Misma regla de asociación.
- **Fechas:** la fecha de la NC no puede ser anterior a la del último comprobante emitido de ese tipo y punto de venta (error 10016). Se usa la fecha de hoy.
- **Una NC no devuelve plata.** El reembolso (medio de pago, cuenta corriente, saldo a favor en la tienda mayorista) sigue en `apps/treasury`/pagos y es un paso aparte.
- **NC a una factura emitida en homologación o por otro sistema (ej. el contador):** si la factura original no es de nuestro sistema, no hay `Comprobante` al que asociar. Se permite cargar un comprobante asociado "externo" (tipo, punto, número, fecha) a mano para ese caso. **A VERIFICAR** con el contador cómo manejarlo.

### 3.12 Integración con el resto del sistema

- **Pedidos:** al autorizar, se completan `SalesDocument.invoice_number`, `invoiced_at` y `fiscal` (JSON con tipo, punto, número, CAE y vencimiento). El flag `invoiced_in_contabilium` deja de usarse para pedidos nuevos y se conserva para el historial.
- **Contabilidad:** se publica un evento a `apps.accounting.post_event` (venta facturada, NC) sin importar modelos de otras apps (ADR 0002, punto 8). Con `ACCOUNTING_ENABLED` apagado no pasa nada.
- **Reportes:** un listado de "IVA ventas" (por alícuota, por mes) para que el contador contraste con ARCA.
- **Alertas** (`apps/alerts`): pedido pagado sin factura después de X horas, comprobantes rechazados, ARCA caída, certificado por vencer (60, 30, 15 y 7 días), diferencia de numeración.
- **Permisos y auditoría:** permisos nuevos (`emit_invoice`, `emit_credit_note`, `manage_arca`, `view_invoice`) y `audit.record` en cada emisión, reintento, cambio de interruptor y carga de certificado.
- **Padrón:** `arca/padron.py` implementa `ARCA_PADRON_BACKEND` y consulta `ws_sr_constancia_inscripcion`, con su propio ticket WSAA (`service = ws_sr_constancia_inscripcion`). Devuelve el diccionario que ya espera `customers.padron.lookup`. Manual: https://www.arca.gob.ar/ws/WSCI/manual_ws_sr_ws_constancia_inscripcion.pdf (vigente v4.1; desde el 11/2/2026 `getPersona_v2` suma `fechaSolicitud` opcional). **A VERIFICAR** URLs de homologación y producción del padrón (no están en las páginas consultadas) y qué datos de prueba hay en homologación; ARCA publica datos de prueba para Alcance 4 (https://www.arca.gob.ar/ws/ws_sr_padron_a4/datos-prueba-padron-a4.txt).

---

## 4. Casos borde y riesgos

### 4.1 Doble emisión
- **Riesgo:** dos clics, dos eventos de pago, dos workers, o un reintento tras un timeout, y se emiten dos facturas del mismo pedido (el CAE es irreversible; solo se corrige con una NC).
- **Defensas:** `idempotency_key` único en la base; `queueing_lock` por pedido; botón "Facturar" deshabilitado mientras haya un comprobante `en_cola` o `enviando`; recuperación por consulta (4.2) antes de reintentar.
- [ ] Test: dos eventos "pagado" simultáneos generan un solo comprobante.

### 4.2 Corte de ARCA o de internet a mitad de la emisión
- **Riesgo:** ARCA autorizó pero no recibimos la respuesta.
- **Defensa:** estado `incierto` y procedimiento de 3.9 (`FECompUltimoAutorizado` + `FECompConsultar`). Nunca se reintenta `FECAESolicitar` a ciegas.
- **Si ARCA está caída varias horas:** los pedidos quedan en cola y se emiten solos al volver; hay alerta. El plazo para emitir tras la venta es corto: la fecha del comprobante solo puede ser ±5 días de hoy (error 10016); pasado eso se usa la fecha de hoy y se registra en el comprobante. **A VERIFICAR** con el contador el plazo legal de emisión.
- **No se usa CAEA (contingencia)** en esta etapa: el manual 4.6 cambió su régimen (RG 5782: los puntos de venta CAEA pasan a ser de contingencia). **A VERIFICAR** si hace falta.

### 4.3 Desfasaje de numeración
- **Riesgo:** otro sistema (Tienda Manager, Contabilium, el contador desde "Comprobantes en línea") emite en el mismo punto de venta y los números se salen de secuencia.
- **Defensas:** **punto de venta exclusivo** del sistema (2.2); el número **siempre** se pide a ARCA, nunca se arma desde un contador local; la tarea de monitoreo compara el último autorizado de ARCA con el último nuestro y alerta si hay una diferencia que no explican nuestros comprobantes.

### 4.4 Vencimiento del certificado
- **Riesgo:** el certificado vence y de un día para otro no se puede facturar.
- **Defensas:** `not_after` leído del certificado; alertas a 60, 30, 15 y 7 días; renovación con el procedimiento de ARCA: pedir un nuevo certificado para el mismo alias con un nuevo CSR ("Agregar certificado", https://www.arca.gob.ar/ws/WSAA/WSAA.ObtenerCertificado.pdf) y cargarlo; el sistema acepta cargar el nuevo mientras el viejo sigue vigente. Anotar el vencimiento en el calendario de Deutsch y de KEI.
- Los certificados de homologación también vencen; si pasa mucho tiempo sin probar, hay que renovarlos.

### 4.5 Reloj del servidor
- **Riesgo:** reloj corrido → ARCA rechaza el pedido de acceso o la fecha del comprobante cae en otro día/mes.
- **Defensas:** NTP en el servidor; la fecha del comprobante se calcula en hora Argentina; si ARCA rechaza el token por hora, la pantalla de estado lo dice.

### 4.6 Comprobantes rechazados y observados
- Un **rechazo (R)** no consume número en ARCA; el comprobante queda `rechazado` con el motivo y se puede corregir y reintentar (dato del cliente, condición de IVA, etc.). Un **aprobado con observaciones** tiene CAE: se guarda y se muestra la observación, no se reintenta.
- **Rechazo parcial en lotes:** no aplica porque se manda de a un comprobante.

### 4.7 Pedido que cambia después de facturado
- **Regla:** un comprobante autorizado **no se edita nunca**. Al cambiar un pedido (cantidades, precio, cliente, dirección) después de facturarlo, el sistema avisa y ofrece: NC total + nueva factura, o NC parcial, según el caso. Cambios de datos solo de envío no afectan la factura.
- **Cambios antes de facturar:** si el pedido está `en_cola` y se modifica, el comprobante se **vuelve a armar** desde el pedido actual antes de enviarlo (no se manda un cálculo viejo). Se compara `imp_total` con `SalesDocument.total` justo antes de emitir y, si no coinciden, se frena y se alerta.
- **Cambio del dato fiscal del cliente después de la factura** (por ejemplo, CUIT mal cargado): la factura conserva la copia congelada del receptor; corregirlo requiere NC y refacturación.

### 4.8 Devolución parcial y anulación
- Cubierto en 3.11. Riesgos: devolver más de lo facturado (se controla por renglón), devolver un renglón facturado en otra factura (cada línea de NC apunta a su `ComprobanteLine`), devolución con mercadería dañada vs. reventa (afecta stock, no la NC).
- **Anular una factura** no existe como tal: se emite una NC. En el sistema, "anulado" es una marca de lectura que aparece cuando las NC cubren el total.

### 4.9 Cambio de sistema (de Tienda Manager a este)
- **Riesgo:** pedidos que el contador ya facturó afuera se vuelven a facturar, o pedidos nuevos quedan sin facturar.
- **Defensas:** `cutover_date` (fecha de corte): lo anterior no se factura desde el sistema; opción de marcar un pedido como "facturado afuera" con el número del comprobante; el flag histórico `is_historical` ya excluye los importados de TiendaQuick. Corte con acuerdo escrito de quién factura desde cuándo.

### 4.10 Datos fiscales mal cargados
- CUIT de la empresa con error, razón social distinta a la de ARCA, condición de IVA equivocada, domicilio fiscal desactualizado: los comprobantes salen mal y solo se corrigen con NC. Defensa: validar el dígito verificador del CUIT, comparar los datos de la empresa con el padrón (`ws_sr_constancia_inscripcion`) al configurar, y exigir confirmación del titular antes de habilitar producción.

### 4.11 Otras alícuotas, redondeos y casos raros
- Mezcla de alícuotas en un mismo pedido: soportado (una `AlicIva` por alícuota). Centavos: el método de 3.7 deja el total igual a lo cobrado; las diferencias que superen la tolerancia de ARCA frenan el envío antes de llamar.
- Pedidos de $0 (promociones 100 %): ARCA no admite comprobantes por importe cero en la mayoría de los casos. **A VERIFICAR**; se bloquea la emisión con mensaje claro.
- Pedido en dólares, o con CUIT de un tipo no soportado: bloqueado con mensaje claro.
- Pedidos de ML con comprador sin DNI/CUIT: Factura B a consumidor final sin identificar mientras no supere el tope.

### 4.12 Seguridad
- Fuga de la clave privada: por eso va cifrada, fuera de logs, y el cifrado depende de `FIELD_ENCRYPTION_KEY`, que se guarda aparte de la base. Plan de respuesta: revocar el certificado en ARCA, generar uno nuevo y rotar la clave Fernet (`credentials.rotate_all()` ya existe).
- Acceso al panel de facturación: solo administradores con verificación en dos pasos.
- Tokens y firmas del WSAA: cifrados en `ArcaTicket` y fuera de logs.
- Los XML guardados (`raw_request`/`raw_response`) no contienen el token ni la firma.

### 4.13 Cambios futuros de ARCA
- ARCA modifica el servicio con frecuencia (manual WSFEv1 pasó de 4.0 a 4.8 entre marzo de 2025 y diciembre de 2026). Cada release de ARCA tiene que revisarse: suscribirse a las novedades de https://www.arca.gob.ar/ws/documentacion/ws-factura-electronica.asp y volver a correr la batería de homologación (sección 5).

---

## 5. Plan de pruebas en homologación y criterio de salida a producción

**Principio:** nada de lo siguiente toca producción. `ARCA_MODE=homologacion`; los comprobantes de prueba quedan marcados `environment=homologacion`.

### 5.1 Pruebas automáticas (sin ARCA)
- [ ] Cálculo de importes con los ejemplos del plan y con centavos raros (999 al 21 %, mezcla de 21 y 10,5 %, descuento prorrateado, envío).
- [ ] Reglas de tipo de comprobante: todas las filas de la tabla 3.6, emisor RI y emisor Monotributo.
- [ ] Mapeo a `FECAESolicitar` (XML generado contra ejemplos del manual).
- [ ] QR (el JSON y el base64 coinciden con el ejemplo oficial de la especificación).
- [ ] Interruptores: sin las tres llaves no sale ni una llamada de emisión a producción.
- [ ] Idempotencia y candado (dos tareas a la vez).
- [ ] Recuperación: respuesta cortada y luego `FECompConsultar` con y sin comprobante autorizado (con `respx`).
- [ ] Traducción de errores de ARCA a mensajes.

### 5.2 Pruebas contra homologación de ARCA
- [ ] Certificado de pruebas cargado; `FEDummy` responde "OK" en los tres componentes.
- [ ] Token: una sola llamada a `LoginCms` en un período de 12 horas de prueba; se reutiliza.
- [ ] Punto de venta de prueba visible en `FEParamGetPtosVenta`.
- [ ] Tablas de referencia bajadas y comparadas con lo que usa el código: tipos de comprobante, documento, alícuotas, monedas, condiciones de IVA del receptor.
- [ ] **Factura A** a un RI; **Factura B** a consumidor final sin identificar; **Factura B** con DNI; B de monto por encima del tope exige documento.
- [ ] Pedido con dos alícuotas y bonificación: `ImpTotal` cierra y no aparece 10048 ni 10051.
- [ ] NC total A y B; NC parcial por renglón; ND.
- [ ] Cada comprobante emitido se vuelve a leer con `FECompConsultar` y coincide con lo guardado (importes y CAE).
- [ ] Rechazos provocados a propósito: CUIT inexistente, condición de IVA no admitida para la clase, número fuera de secuencia, fecha fuera de rango.
- [ ] Corte simulado: cortar la conexión después de enviar y verificar que no se duplica el comprobante.
- [ ] PDF y QR: leer el QR con un celular y verificar que abre la página de ARCA con los datos del comprobante.
- [ ] Mail: se arma el mail con PDF adjunto (a una casilla de prueba).
- [ ] Padrón: consulta de un CUIT de prueba y de uno inexistente.
- [ ] Reloj: probar con el reloj del servidor corrido unos minutos y ver el mensaje.

### 5.3 Criterio de salida a producción (todos tienen que cumplirse)
- [ ] Todas las pruebas de 5.1 y 5.2 pasan y quedó el registro (capturas o lista de comprobantes de prueba y sus CAE de homologación).
- [ ] **El contador revisó** un PDF de cada tipo (A, B, NC A, NC B) y dio el OK por escrito, incluida la leyenda de transparencia fiscal y los datos del emisor.
- [ ] Decisiones del contador respondidas (2.7).
- [ ] Datos de la empresa verificados por el titular (CUIT, razón social, condición de IVA, domicilio, IIBB, inicio de actividades).
- [ ] Certificado de producción cargado, con fecha de vencimiento anotada y alertas funcionando; relación con wsfe creada.
- [ ] Punto de venta de producción creado y distinto de cualquier otro en uso.
- [ ] Monitoreo y alertas probados (ARCA caída, certificado por vencer, pedido sin facturar).
- [ ] Plan de reversa: cómo apagar la emisión (interruptor 2) y volver a que el contador facture afuera; cómo anular un comprobante erróneo con NC.
- [ ] **OK explícito del dueño del negocio** para pasar el dato "invoice" a "Sistema" (tercera llave) y encender producción.
- [ ] **Primera emisión real supervisada:** una factura de bajo monto, con el contador presente; verificar CAE, PDF y QR contra ARCA ("Comprobantes en línea" o la verificación por QR) antes de habilitar la emisión automática.
- [ ] Emisión automática prendida de a poco: primero solo botón manual unos días, después la automática.

---

## 6. Cronograma y estimación

Las horas son de KEI (desarrollo, pruebas y revisión) y son aproximadas; incluyen un 20 a 30 % de imprevistos porque el servicio de ARCA tiene rarezas que recién aparecen en homologación. Lo que depende de Deutsch o del contador está aparte porque es lo que más suele demorar.

| Etapa | Qué incluye | Horas | Qué la bloquea |
|---|---|---|---|
| **0. Decisiones y trámites de Deutsch** | Responder 2.7; punto de venta; certificado de pruebas; WSASS | (Deutsch: 2 a 4 h de trabajo, 1 a 3 semanas de calendario) | Que haya una persona con clave fiscal de nivel suficiente; respuestas del contador. Bloquea la etapa 2 en adelante (la 1 se puede avanzar con mocks). |
| **1. Base** | App `apps/invoicing`, modelos y migraciones, `InvoicingSettings`, `PointOfSale`, `ArcaCredential`, comandos de CSR y carga de certificado, guardia de tres llaves, permisos, auditoría, ADR 0003 | 24 a 32 | ADR aprobado. |
| **2. Conexión con ARCA** | Cliente WSAA (firma CMS, cache de ticket), cliente WSFEv1 (`FEDummy`, último autorizado, `FECAESolicitar`, `FECompConsultar`, tablas), manejo de errores, pantalla de estado | 36 a 48 | **Certificado de homologación de Deutsch** (etapa 0). |
| **3. Factura A/B desde un pedido** | `rules.py`, `calc.py` (IVA por alícuota, prorrateo, canal mayorista), mapeo completo, botón "Facturar", listado y detalle, tests numéricos | 36 a 48 | Etapa 2 y respuestas del contador sobre envío y cupones. |
| **4. PDF, QR y mail** | PDF con ORIGINAL y DUPLICADO, QR, transparencia fiscal, mail con adjunto, reimpresión por rango | 20 a 28 | Etapa 3. Revisión del contador del PDF. |
| **5. Cola, reintentos y recuperación** | Procrastinate, idempotencia, candado por punto de venta y tipo, estado "incierto" y recuperación, `FEDummy` periódico, alertas, facturación automática al cobrar | 28 a 36 | Etapa 3. Decisión de "cuándo se factura". |
| **6. Notas de crédito y débito** | NC total y parcial, tope por renglón, `CbtesAsoc`, ND, integración con devoluciones | 24 a 32 | Etapa 3. |
| **7. Padrón** | Servicio de constancia de inscripción, `ARCA_PADRON_BACKEND`, validación de CUIT | 10 a 16 | Certificado asociado a ese servicio (etapa 0, 2.5). |
| **8. Contabilidad e informes** | Evento contable, listado de IVA ventas, exportable para el contador | 12 a 20 | `ACCOUNTING_ENABLED` y plan de cuentas validado por el contador. |
| **9. Homologación completa y endurecimiento** | Batería de 5.2, ajustes por rarezas, pruebas de carga y de cortes, documentación y runbook | 24 a 32 | Etapas 2 a 6. |
| **10. Salida a producción** | Certificado de producción, primera emisión supervisada, emisión automática gradual | 8 a 14 | **Certificado de producción**, OK del contador y del dueño (5.3). |
| **Total KEI** | | **~220 a 306** (sin las etapas 7 y 8, 190 a 250) | |

**Ajuste honesto:** el rango sin padrón ni contabilidad (etapas 1 a 6, 9 y 10) es de unas **190 a 250 horas**; con padrón y contabilidad, **220 a 306**. A razón de 20 a 25 horas efectivas por semana, son de **9 a 14 semanas** de calendario si no hay esperas. Con las esperas de trámites y el criterio de salida, contar **3 a 4 meses** hasta emisión automática en producción.

**Camino crítico:** punto de venta + certificado de pruebas (etapa 0) → conexión (2) → factura (3) → homologación completa (9) → certificado de producción y OK del contador (10). El resto se puede hacer en paralelo con mocks.

---

## 7. Anexo

### 7.1 Glosario simple

- **ARCA:** la Agencia de Recaudación y Control Aduanero. Es el nombre actual de la ex AFIP.
- **CUIT:** el número de identificación fiscal de la empresa. **CUIL/CDI/DNI:** identificaciones de personas.
- **Clave fiscal:** la contraseña personal con la que se entra a los servicios de ARCA. Nunca se comparte.
- **Factura electrónica:** factura que ARCA autoriza antes de entregarla.
- **CAE:** Código de Autorización Electrónico, 14 dígitos que ARCA devuelve cuando aprueba la factura. Sin CAE, no es válida. Tiene fecha de vencimiento.
- **CAEA:** código de autorización anticipado, para contingencias. No se usa acá.
- **Punto de venta:** "talonario" de ARCA. Cada uno tiene su propia numeración por tipo de comprobante.
- **Factura A / B / C:** A va de Responsable Inscripto a Responsable Inscripto o Monotributista (IVA discriminado). B va a consumidores finales, exentos y no alcanzados (IVA incluido en el precio). C la emiten los Monotributistas.
- **Nota de crédito (NC) / nota de débito (ND):** comprobantes que corrigen una factura: la NC resta (devoluciones, anulaciones), la ND suma (recargos).
- **WSAA:** el servicio de ARCA que autentica al sistema y le da un token.
- **WSFEv1 / wsfe:** el servicio de ARCA para autorizar facturas electrónicas.
- **WSFEX:** el servicio de facturas de exportación. No se usa acá.
- **WSASS:** el autoservicio de ARCA para sacar certificados de pruebas.
- **Padrón (constancia de inscripción):** consulta de datos de un CUIT.
- **Homologación:** ambiente de pruebas de ARCA, sin efecto fiscal. **Producción:** el real; un CAE emitido ahí es definitivo.
- **Certificado digital / clave privada / CSR:** el certificado (`.crt`) es la "credencial" que ARCA emite; la clave privada (`.key`) es el secreto que prueba que sos vos; el CSR (`.csr`) es el pedido que se manda a ARCA para que emita el certificado.
- **Computador fiscal / alias:** nombre con el que ARCA registra el certificado.
- **Relación de clave fiscal / delegación:** la autorización de un CUIT para que otro (persona o computador fiscal) use un servicio en su nombre.
- **Token y sign:** el "pase" que devuelve el WSAA, válido unas 12 horas.
- **Condición frente al IVA del receptor:** el dato de cómo está inscripto el cliente. Obligatorio en cada comprobante (RG 5616).
- **QR de la factura:** código que lleva los datos del comprobante y permite verificarlo en ARCA (RG 4291).
- **Transparencia fiscal:** leyenda de IVA contenido que llevan las facturas a consumidor final (Ley 27.743).
- **FCE MiPyME:** factura de crédito electrónica para grandes compradores. Fuera de alcance.
- **Idempotencia:** que repetir una orden no produzca dos resultados (un pedido, una factura).

### 7.2 URLs oficiales y fuentes

**ARCA, servicios web (oficial):**
- Web services de factura electrónica (manuales): https://www.arca.gob.ar/ws/documentacion/ws-factura-electronica.asp
- Manual del desarrollador WSFEv1, v4.8 (revisión 01/12/2026): https://www.arca.gob.ar/ws/documentacion/manuales/manual-desarrollador-ARCA-COMPG.pdf
- Homologación externa (manuales con las adecuaciones de la RG 5616): https://www.arca.gob.ar/ws/documentacion/homologacion-externa.asp y https://www.arca.gob.ar/fe/ayuda/documentos/wsfev1-RG-4291.pdf
- WSAA (URLs, especificación técnica): https://www.arca.gob.ar/ws/documentacion/wsaa.asp
- Certificados (producción y testing): https://www.arca.gob.ar/ws/documentacion/certificados.asp
- Guía de certificados de producción: https://www.arca.gob.ar/ws/WSAA/WSAA.ObtenerCertificado.pdf
- Guía de delegación de web services: https://www.arca.gob.ar/ws/WSAA/ADMINREL.DelegarWS.pdf
- WSASS (homologación): guía https://www.arca.gob.ar/ws/WSASS/WSASS_como_adherirse.pdf y manual https://www.arca.gob.ar/ws/WSASS/html/index.html
- Catálogo de otros web services (padrón): https://www.arca.gob.ar/ws/documentacion/catalogo.asp
- Manual constancia de inscripción: https://www.arca.gob.ar/ws/WSCI/manual_ws_sr_ws_constancia_inscripcion.pdf
- Datos de prueba padrón A4: https://www.arca.gob.ar/ws/ws_sr_padron_a4/datos-prueba-padron-a4.txt
- Manual padrón A13: https://www.arca.gob.ar/ws/ws-padron-a13/manual-ws-sr-padron-a13-v1.4.pdf
- QR (página y especificación): https://www.arca.gob.ar/fe/qr/ y https://www.arca.gob.ar/fe/qr/documentos/QRespecificaciones.pdf
- Guía de puntos de venta: https://arca.gob.ar/guias/paso-a-paso/Guia-Como-emito-factura-electronica-y-punto-de-venta.pdf
- Factura de crédito electrónica MiPyME: https://www.afip.gob.ar/facturadecreditoelectronica/ (**A VERIFICAR**: umbral y plazos vigentes)

**Endpoints (del manual WSFEv1 y de la página de WSAA):**
- WSAA homologación: https://wsaahomo.afip.gov.ar/ws/services/LoginCms
- WSAA producción: https://wsaa.afip.gov.ar/ws/services/LoginCms
- WSFEv1 homologación: https://wswhomo.afip.gov.ar/wsfev1/service.asmx (WSDL: `?WSDL`)
- WSFEv1 producción: https://servicios1.afip.gov.ar/wsfev1/service.asmx (WSDL: `?WSDL`)
- Portal de acceso con clave fiscal: https://www.arca.gob.ar (y el login citado en la página de certificados: https://auth.afip.gob.ar/contribuyente_/login.xhtml)

**Normas:**
- RG 5616/2024 (condición frente al IVA del receptor): https://www.argentina.gob.ar/normativa/nacional/norma-407369/texto
- RG 5614/2024 (transparencia fiscal al consumidor, Ley 27.743): https://www.argentina.gob.ar/normativa/nacional/norma-407183/texto
- RG 5700/2025 (tope de identificación del consumidor final, $10.000.000): https://biblioteca.afip.gob.ar/dcp/REAG09005700_2025_05_26
- RG 4291 (régimen de factura electrónica y QR): citada en el manual y en https://www.arca.gob.ar/fe/qr/
- RG 5782 (CAEA como contingencia) y RG 5866 (entidades financieras y seguros): citadas en el historial del manual WSFEv1.
- RG 5329/2023 (percepción de IVA): https://biblioteca.afip.gob.ar/dcp/REAG01005329_2023_02_20 (fuera de alcance mientras Deutsch no sea agente)

**Fuentes secundarias consultadas (no oficiales; sirven para orientar, no para decidir):**
- https://yo-facturo.com/dev/arca/ (WSAA, delegación, errores)
- https://www.iprofesional.com/impuestos/464104-nuevo-requisito-arca-puede-trabar-emision-facturas (rechazo desde diciembre)
- https://siap.blogdelcontador.com.ar/novedades/arca-rechazara-facturas-sin-condicion-iva-receptor-diciembre-2026/
- https://www.iprofesional.com/impuestos/446496-desde-que-valor-se-debe-identificar-consumidor-final

### 7.3 Lista de puntos A VERIFICAR

1. Condición de IVA del emisor (RI, Monotributo o Exento) y por lo tanto qué clases se emiten.
2. Fecha exacta del rechazo por falta de `CondicionIVAReceptorId` (fuentes secundarias dicen 1/12/2026) y tabla vigente de códigos y clases tras el cambio de la clase M (manual 4.1).
3. Monto vigente del tope de identificación del consumidor final ($10.000.000 por RG 5700; el manual remite a "RG4444").
4. Nivel de clave fiscal necesario para administrar certificados y relaciones.
5. Nombres exactos de menús del portal de ARCA (punto de venta, Administración de Certificados Digitales, Administrador de Relaciones) y del "Sistema" a elegir para el punto de venta.
6. Cómo se habilita el punto de venta en homologación para el CUIT.
7. Vigencia del certificado emitido por ARCA (no la fija el documento oficial) y formato exacto del subject del CSR.
8. Duración exacta del ticket de WSAA, texto del error al pedir uno con otro vigente, y tolerancia de reloj.
9. Que el formato CMS generado con `cryptography` sea aceptado por el WSAA (si no, firmar con OpenSSL).
10. Código y texto del error de WSAA cuando falta la relación con el servicio (600 `ValidacionDeToken`).
11. URLs de homologación y producción del padrón (`ws_sr_constancia_inscripcion`) y datos de prueba.
12. Tratamiento de renglones no gravados o exentos y alícuota del envío.
13. Valor de "Otros impuestos nacionales indirectos" en la leyenda de transparencia fiscal.
14. Comportamiento de ARCA ante comprobantes por $0 y plazo legal de emisión tras la venta.
15. Si algún cliente depende de la Factura M; si hace falta CAEA.
16. Si es necesario mandar `FchVtoPago` para cuenta corriente.
17. Umbral y plazos de la Factura de Crédito Electrónica MiPyME (el $5.549.862 de `docs/contabilium/01-facturacion.md` no se confirmó).
18. Licencia y mantenimiento de librerías abiertas (PyAfipWs, otras) si se decide usarlas en lugar del cliente propio.
19. Tratamiento de `discount_total` por canal (cupón vs. saldo a favor) con casos reales de Tiendanube, Mercado Libre y mayorista.
20. Cómo emitir una NC sobre una factura que hizo otro sistema (comprobante asociado externo).
