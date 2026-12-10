# 07 · Contabilidad, centros de costo y multimoneda

Relevado el 2026-12-09.

> **Aviso de fuente.** El módulo de Contabilidad **no está en el plan de Deutsch** (Plan Pro; la ayuda dice que la contabilidad va "desde el plan Full"). En el menú aparece en gris y sus URLs (`/modulos/contabilidad/plandecuentas.aspx` y otras) redirigen a `/v3/dashboard`. No se intentó saltear el bloqueo. Por eso lo que dice este documento sobre plan de cuentas, asientos, libros, balance y estado de resultados sale de la **ayuda pública** [ayuda] y de los **scripts** de las pantallas que sí se ven [script]. Lo que sí se vio en vivo (fechas de cierre, centros de costos, moneda, reportes por centro de costo, campos "Cuenta contable" ocultos en facturas, compras y productos) va como [pantalla]. No hay documentación pública de la API de Contabilium para contabilidad (búsqueda sin resultados). Todo se leyó por GET; no se tocó ningún botón ni configuración.

## 1. Resumen

- **Qué es en Contabilium.** Un libro contable alimentado por asientos automáticos: cada factura, compra, cobranza, pago, movimiento de caja o banco, cheque y ajuste de stock dispara un asiento con cuentas que se configuran una sola vez ("Configurar asientos automáticos"). Arriba de eso: asientos manuales y modelo, cierre y apertura, ajuste por inflación, libros diario y mayor, balance y estado de resultados.
- **Qué usa hoy Deutsch.** Nada del libro contable (no lo tiene). Sí usa **centros de costos** (tiene cargados General, Local, Online y Mayorista) y tiene ARS como única moneda (USD disponible pero sin habilitar).
- **Qué resuelve para nuestro sistema.** Es el núcleo transversal: todos los módulos que mueven plata o mercadería tienen que dejar un asiento. Lo diseñamos como **un servicio único que recibe un evento de negocio y genera el asiento según reglas configurables**, idempotente y reversible.
- **Prioridad sugerida.** Primero centros de costo y el "contrato de eventos" (barato, ordena todo lo demás); después libro diario y mayor con exportación para el contador; balance, estado de resultados, cierre y multimoneda al final.
- **Riesgo principal.** No tenemos costo de mercadería en el sistema (no hay campo de costo en `Variant` ni en `StockMovement`): sin eso no hay asiento de costo de mercadería vendida ni estado de resultados útil.

## 2. Pantallas

### 2.1 Pantallas del módulo Contabilidad (bloqueadas en el plan de Deutsch)

Menú "Contabilidad" [pantalla]: Plan de cuentas, Libro diario, Libro diario copiativo, Libro mayor, Balance general, Asientos manuales, Estado de resultado, Modificar cuentas masivamente, Reprocesar asientos. En Herramientas → Importación masiva también aparecen, en gris, "Plan de cuentas" y "Asientos Contables". Las URLs salen del buscador interno del script común [script].

| Pantalla | URL | Para qué sirve | Acciones conocidas | Fuente |
|---|---|---|---|---|
| Plan de cuentas | `/modulos/contabilidad/plandecuentas.aspx` | Árbol de cuentas (carpetas = cuentas superiores, hojas = imputables) | Opciones: Nueva cuenta, Modificar cuenta, Eliminar cuenta (solo sin asientos), Importar plan (CSV, **borra el plan anterior**, solo si todavía no hay asientos automáticos), Configurar asientos automáticos, Crear asiento de cierre, Crear asiento de ajuste por inflación | [ayuda] [gestionar plan](https://ayuda.contabilium.com/hc/es/articles/360012937574), [eliminar](https://ayuda.contabilium.com/hc/es/articles/360041080934), [renombrar](https://ayuda.contabilium.com/hc/es/articles/360041558093) |
| Configurar asientos automáticos | dentro de Plan de cuentas → Opciones | Cuenta contable por "rol" en cada operación | Secciones: Compras, Ventas, Stock, Entidades/Cajas/Cheques (incluye "Cuenta superior para cajas y bancos" y "Diferencias de caja"), Percepciones, Retenciones (por jurisdicción de IIBB), Cierres contables, Ajuste por inflación, Diferencias por tipo de cambio. Al final, "Filtros de búsqueda" de Compras y Ventas: qué cuentas se ofrecen en el campo "Cuenta contable" al cargar una factura o compra | [ayuda] [configurar asientos](https://ayuda.contabilium.com/hc/es/articles/360013054993), [turnos PDV](https://ayuda.contabilium.com/hc/es/articles/46732217429779) |
| Asientos manuales | `/modulos/contabilidad/asientosManuales.aspx` | Listado y alta de asientos a mano | Nuevo asiento manual; Otras acciones → Crear nuevo asiento modelo; "Aceptar y guardar como modelo"; eliminar (el ajuste por inflación también se borra desde acá) | [ayuda] [asiento manual](https://ayuda.contabilium.com/hc/es/articles/360013054833), [asiento modelo](https://ayuda.contabilium.com/hc/es/articles/360017037153) |
| Reprocesar asientos | `/modulos/contabilidad/asientosPendientes.aspx` | Regenera asientos automáticos después de cambiar cuentas de activo o pasivo en la configuración | Filtros (campos no visibles) y botón Reprocesar; devuelve un detalle con comprobante y error por cada uno que falla. Desde el detalle de un comprobante hay "reprocesar por ID" | [ayuda] [reprocesar](https://ayuda.contabilium.com/hc/es/articles/360013054733), [script] `common.js` |
| Modificar cuentas masivamente | (sin URL visible) | Cambia la cuenta de resultado (o de activo en compras) elegida en facturas de venta o compra ya cargadas | Filtros por tipo de operación y botón Procesar. Si el comprobante tenía varias líneas con cuentas distintas, **todas quedan en la única cuenta elegida** | [ayuda] [modificar imputaciones](https://ayuda.contabilium.com/hc/es/articles/360060833413) |
| Libro diario / diario copiativo | `/modulos/contabilidad/LibroDiario.aspx`, `LibroDiarioCopiativo.aspx` | Asientos en orden cronológico; el copiativo es el formato para rubricar | Descarga | [ayuda] [libros](https://ayuda.contabilium.com/hc/es/articles/360013055913) |
| Libro mayor | `/modulos/contabilidad/LibroMayor.aspx` | Movimientos y saldo por cuenta | Desde cualquier factura, cobranza, compra o pago hay un link "Ver asiento" que abre el asiento en un modal (fecha, leyenda y líneas) | [script] `common.js` (`obtenerDetalleAsiento`) |
| Balance general | `/modulos/reportes/BalanceGeneral.aspx` | Saldos por cuenta a una fecha | Dos vistas: "Custom" y "Oficial" (cada cuenta puede excluirse de una u otra); filtro con/sin ajuste por inflación | [ayuda] [plan de cuentas](https://ayuda.contabilium.com/hc/es/articles/360012937574), [inflación](https://ayuda.contabilium.com/hc/es/articles/360040820914) |
| Estado de resultado | `/modulos/reportes/EstadoResultado.aspx` | Ingresos y egresos del período | Descarga | [ayuda] |

### 2.2 Pantallas que sí se ven

| Pantalla | URL | Qué muestra | Fuente |
|---|---|---|---|
| Fechas de cierre | `/modulos/miCuenta/fechasCierre.aspx` (Mi cuenta → Configuración impositiva) | Dos fechas: **Fecha de restricción de carga** ("NO se podrán ingresar, editar y/o eliminar movimientos con fecha anterior a la ingresada") y **Fecha de cierre del ejercicio**. Botón "Guardar cambios". A Deutsch le aparecen las dos aunque la ayuda dice que la segunda es solo con módulo contable | [pantalla], [ayuda] [fechas de cierre](https://ayuda.contabilium.com/hc/es/articles/360043306653) |
| Centros de costos | `/modulos/miCuenta/centrosCostos.aspx` (Mi cuenta → Empresa) | Casilla "¿Usar centros de costos para ventas? (Desde plan Pro)", alta de centro (nivel 1), alta de ítems debajo (nivel 2), editar nombre, eliminar, arrastrar para ordenar. **Deutsch tiene cuatro centros, cada uno con un ítem del mismo nombre: General, Local, Online, Mayorista. La casilla de ventas está apagada** | [pantalla], [script] `centrosCostos.js`, [ayuda] [centros de costos](https://ayuda.contabilium.com/hc/es/articles/360042632153) |
| Moneda | `/v3/account/currency` (Mi cuenta → Empresa) | Moneda principal: Pesos (ARS), habilitada. Moneda secundaria: Dólar (USD), "Disponible sólo para planes Pro, Full y Enterprise", botón **Habilitar** (no se tocó). Link a la ayuda de gestión bimonetaria | [pantalla] |
| Actualizar tipo de cambio global | modal `modalExchange` en el encabezado de todas las pantallas viejas | Campo "Tipo de cambio global $", casilla "Actualizar integraciones", muestra la última vez que se corrió. Corre en segundo plano y avisa por mail | [pantalla], [script] `common.js` |
| Cambio de moneda a todos mis productos | modal `modalCambioMoneda` en Productos y servicios | Pide un tipo de cambio y pasa **todos** los productos a la moneda secundaria; aviso: "Los historiales de los precios se eliminarán". Irreversible según la ayuda | [script] `conceptos.js`, [ayuda] [impacto bimonetario](https://ayuda.contabilium.com/hc/es/articles/57942120360211) |
| Egresos por CC | `/modulos/reportes/compras-por-categoria.aspx` | Gráfico y tabla Centro de costo / Importe; filtros Fecha desde/hasta, Cotizaciones (No incluir / Incluir), Moneda; click en un centro abre el detalle | [pantalla], [script] |
| Egresos mensuales por CC | `/modulos/reportes/compras-por-categoria-mensual.aspx` | Tabla por mes de un año; filtros Año, Cotizaciones, Moneda, "Incluir IVA" | [pantalla], [script] |
| Ingresos vs Egresos por CC | `/modulos/reportes/IngresosEgresosCategorias.aspx` | Columnas Categoría / Ingresos / Egresos / Saldos; filtros Fecha desde/hasta, Cotizaciones, Moneda, Incluir IVA | [pantalla], [script] |
| Comparativo | `/modulos/reportes/ventas-vs-compras.aspx` | Por mes: Compras, Ventas, Pagos, Cobranzas, con detalle al hacer click; filtros Cotizaciones y Moneda | [pantalla], [script] |

**Ojo con "Cotizaciones".** En estos reportes el filtro "Incluir cotizaciones" no tiene que ver con el tipo de cambio: en Contabilium "cotización" es el **comprobante interno no fiscal** (la ayuda recomienda cargar saldos iniciales de clientes y proveedores "como un comprobante interno (cotización)" [ayuda] [aclaraciones](https://ayuda.contabilium.com/hc/es/articles/31392059190547)). El filtro decide si esos comprobantes internos suman. [inferido] — se confirma comparando el reporte con y sin el filtro en una cuenta que tenga cotizaciones cargadas.

### 2.3 Campos contables escondidos en otras pantallas

Las pantallas de Deutsch traen los campos contables en el HTML pero ocultos, porque `hdnUsaPlanCorporativo` (o `hdnPlanCorporativo` en productos) llega vacío o en 0 [pantalla] [script]:

| Pantalla | Campo | Cuándo se pide | De dónde salen las opciones |
|---|---|---|---|
| Factura de venta `/comprobantese.aspx` | `ddlPlanDeCuentas` por **línea** ("Cuenta"), obligatorio si hay contabilidad ("Debes ingresar la cuenta contable.") | Al agregar cada ítem | El select viene vacío del servidor; se llenaría con las cuentas del "Filtro de búsqueda de Ventas". Al elegir un producto se precarga su `idPlanDeCuentaVenta` |
| Factura de venta | `ddlCategoria` por línea: centro de costo (grupo = centro, opción = ítem) | Opcional | `/common.aspx/obtenerCategorias` (GET) |
| Compra `/modulos/compras/comprase.aspx` | `ddlPlanDeCuentas` (obligatorio con contabilidad) y `ddlCategoria` a nivel comprobante | Al cargar la compra | Precarga la última cuenta usada con ese proveedor (`ObtenerUltimaCuentaContableCliente`) y el último centro (`ObtenerUltimaCategoriaComprobanteCliente`) |
| Producto `/conceptose.aspx` | `ddlPlanDeCuentasCompra`, `ddlPlanDeCuentasVentas`, `ddlPlanDeCuentasMercaderia` | Solapa "Información adicional" | Plan de cuentas. La ayuda advierte que **cuenta compra y cuenta mercadería deben coincidir** (con una entra el stock y con la otra sale) [ayuda] [cuenta mercadería](https://ayuda.contabilium.com/hc/es/articles/360059317913) |
| Movimiento de caja `/modulos/tesoreria/caja.aspx` | `ddlPlanDeCuentas` (contrapartida), `ddlCategoria` (centro), moneda y tipo de cambio | En el alta del movimiento | Plan de cuentas |
| Movimiento de fondos `MovimientoDeFondose.aspx` | `ddlPlanDeCuentaOrigen` y `ddlPlanDeCuentaDestino` | Siempre visibles | Las cajas y entidades de la cuenta (`BANCO_<id>` y `CAJA_<id>`): en Deutsch, Default, MercadoPago, PagoNube y Caja en pesos. No pueden ser iguales |

## 3. Entidades y campos

Reconstruidas desde la ayuda y los parámetros que mandan los scripts. Los tipos son nuestros.

### 3.1 Cuenta contable

| Campo | Tipo | Oblig. | Valores | Regla | Fuente |
|---|---|---|---|---|---|
| Cuenta superior | FK a cuenta | Sí (salvo raíces) | Rubro o subrubro | Las superiores (carpetas: Activo, Pasivo, Patrimonio Neto, Resultado) **no reciben asientos** | [ayuda] |
| Código | texto numérico jerárquico (`1.4`, `4.4`) | Sí | | Único en el plan, "consecutivo a las demás" | [ayuda] |
| Descripción | texto | Sí | | Única en el plan | [ayuda] |
| Admite asiento manual | sí/no | Sí | | Si es no, la cuenta solo la usan los automáticos | [ayuda] |
| Excluir del balance custom | sí/no | | | Vista alternativa del balance | [ayuda] |
| Excluir del balance oficial | sí/no | | | Recomiendan "NO"; si es sí, los asientos que la usen dan error | [ayuda] |
| Tipo (activo, pasivo, PN, resultado) | derivado | | | Sale de la raíz del árbol (código 1, 2, 3, 4/5) | [inferido]: confirmarlo en un plan por defecto de una cuenta Full |

Reglas extra [ayuda]: al crear una caja se crea sola su cuenta debajo de "Cuenta superior para cajas y bancos"; solo se eliminan cuentas sin asientos; el plan por defecto trae "4.4 RECPAM".

### 3.2 Asiento y líneas

| Campo | Tipo | Regla | Fuente |
|---|---|---|---|
| Fecha | fecha | Respeta la fecha de restricción de carga | [ayuda] |
| Leyenda | texto | Identifica el asiento (en los automáticos la arma el sistema) | [ayuda], [script] `ObtenerAsiento` devuelve Fecha, Leyenda, IDAsiento |
| Tipo de cambio | decimal | "si corresponde"; la contabilidad siempre se expresa en ARS | [ayuda] |
| Origen | Ventas, Cobranzas, Compras, Pagos, Caja, Stock, Manual, Cierre, Apertura, Ajuste por inflación | Los automáticos se identifican por tipo de origen + id del comprobante | [script] `obtenerDetalleAsiento(tipo, id)` |
| Línea: cuenta | FK | Solo imputables | [ayuda] |
| Línea: debe / haber | decimal | Suma debe = suma haber; si no, el comprobante se guarda **pero el asiento no** ("no coinciden el Debe y el Haber") | [script] `cobranzas.js`, `pagos.js` |
| Línea: CC/DN | FK a centro de costo | Solo si la cuenta es de resultado | [ayuda] |
| Asiento modelo | plantilla con las mismas líneas | Se elige al cargar un manual | [ayuda] |

### 3.3 Centro de costo

| Campo | Tipo | Regla | Fuente |
|---|---|---|---|
| nivel | 1 (centro) o 2 (ítem) | Solo dos niveles. Los comprobantes se asignan al ítem (nivel 2) | [script] `guardarItem` manda `nivel`, `idPadre`, `nombre` |
| nombre | texto | Hay nombres "no permitidos" (validación del servidor, regla desconocida) | [script] |
| slug | texto | Se ve y edita junto al nombre | [script] |
| orden | entero | Arrastrar y soltar | [script] |
| Borrado | | No se borra un centro con ítems ni un ítem "asociado a uno o más ingresos/egresos"; solo se renombra | [script], [ayuda] |
| Usar en ventas | sí/no por cuenta | Si está apagado, el centro solo se pide en compras y movimientos de dinero | [pantalla] |

Dónde se asigna [ayuda]: factura de venta (por línea), compra, movimiento de caja, movimiento bancario y movimiento de fondos. En asientos manuales, solo en cuentas de resultado.

### 3.4 Configuración contable de la empresa

| Campo | Valores | Regla | Fuente |
|---|---|---|---|
| Fecha de restricción de carga | fecha | Bloquea crear, editar o eliminar con fecha anterior en compras, ventas, cobranzas, pagos, movimientos de stock, de fondos y de tesorería | [pantalla], [ayuda] |
| Fecha de cierre del ejercicio | fecha | Referencia para el asiento de cierre | [pantalla], [ayuda] |
| Método de valuación de inventario | PPP (por defecto), PEPS, UEPS | **No se puede cambiar una vez elegido.** El costo se registra junto con el asiento de cada venta, en "Costo de Mercadería Vendida" | [ayuda] [valuación](https://ayuda.contabilium.com/hc/es/articles/1500003957141) |
| Cuentas por rol | ver 5.3 | | [ayuda] |

### 3.5 Moneda y tipo de cambio

| Campo | Valores | Regla | Fuente |
|---|---|---|---|
| Moneda principal | ARS | Fija; la contabilidad y los reportes impositivos siempre en ARS | [pantalla], [ayuda] |
| Moneda secundaria | USD | Se habilita aparte; en Deutsch está deshabilitada (`hdnIDMonedaSecundaria=0`) | [pantalla] |
| Tipo de cambio global | decimal (ARS por 1 USD) | Se carga a mano o se actualiza solo con el oficial todos los días a las 07:00 | [ayuda] [tipo de cambio](https://ayuda.contabilium.com/hc/es/articles/57942120252435) |
| Historial de cotizaciones | por día | Las ventas online en USD se facturan con la cotización guardada para el día de la venta | [ayuda] |
| Tipo de cambio por comprobante | decimal | Factura, compra, cobranza, pago, caja y movimiento de fondos mandan `tipoDeCambio` (0 o 1 si es la misma moneda) | [script] |
| Moneda por producto | ARS o USD | No se puede cambiar después de cargar el producto; combos de una sola moneda | [ayuda] |
| Moneda por caja o entidad | ARS o USD | No se mezclan: a una caja en pesos no se le deposita en dólares | [ayuda] |

## 4. Flujos y estados

### 4.1 De la operación al asiento

```mermaid
flowchart LR
    F[Factura / NC / ND] --> G{¿empresa con contabilidad?}
    C[Compra] --> G
    CO[Cobranza] --> G
    P[Pago] --> G
    CJ[Movimiento de caja / banco / fondos] --> G
    CH[Cheque acreditado / rechazado] --> G
    ST[Modificación de stock con 'Crear asientos'] --> G
    G -- no --> X[Sin asiento]
    G -- sí --> R[Reglas: cuentas por rol + cuenta de la línea / producto / caja]
    R --> V{¿Debe = Haber y fecha habilitada?}
    V -- sí --> A[Asiento automático]
    V -- no --> E[Comprobante guardado, asiento NO: aviso y queda para reprocesar]
    E -.-> RP[Reprocesar asientos]
    RP --> A
```

Fuentes: [script] cada pantalla llama `GenerarAsientosContables(id)` después de guardar, en una segunda llamada (factura en `comprobantese.aspx`, movimiento de caja en `cajase.aspx`); cobranzas y pagos lo hacen dentro del mismo guardado y devuelven "generado correctamente, pero los asientos contables asociados… no pudieron ser guardados". Modificación de stock: casilla "Crear asientos automáticos" [ayuda] [modificación de stock](https://ayuda.contabilium.com/hc/es/articles/360013047753). El stock inicial cargado al crear un producto **no** genera asiento [ayuda]. Los cheques que no están en estado Acreditado no generan asiento [ayuda] [cheques](https://ayuda.contabilium.com/hc/es/articles/360041759974).

### 4.2 Ciclo del ejercicio

```mermaid
stateDiagram-v2
    [*] --> Abierto: asiento de apertura (automático tras el cierre anterior, o manual el primer año)
    Abierto --> Abierto: asientos automáticos y manuales
    Abierto --> Ajustado: asiento de ajuste por inflación (uno por ejercicio)
    Ajustado --> Cerrado: asiento de cierre (cuentas patrimoniales y de resultado)
    Abierto --> Cerrado: asiento de cierre
    Cerrado --> Abierto: eliminar asiento de cierre (papelera en Plan de cuentas)
    Cerrado --> [*]: apertura del ejercicio siguiente
```

Fuente: [ayuda] [cierre](https://ayuda.contabilium.com/hc/es/articles/360041082334), [inflación](https://ayuda.contabilium.com/hc/es/articles/360040820914). Antes de cerrar, si "Resultado del ejercicio" tiene saldo de inicio hay que reclasificarlo a mano a "Resultados no asignados".

### 4.3 Corrección de imputaciones

```mermaid
flowchart TD
    Q{¿Qué cambió?} -->|Cuenta de activo/pasivo en la configuración por rol| RP[Reprocesar asientos]
    Q -->|Cuenta de resultado elegida en facturas o compras ya cargadas| MM[Modificar cuentas masivamente]
    Q -->|Cuenta usada en asientos que se quiere borrar| D{¿asientos manuales?}
    D -->|sí| BM[Borrar los asientos manuales]
    D -->|no, automáticos| RP
```

Fuente: [ayuda] [reprocesar](https://ayuda.contabilium.com/hc/es/articles/360013054733), [modificar imputaciones](https://ayuda.contabilium.com/hc/es/articles/360060833413), [eliminar cuenta](https://ayuda.contabilium.com/hc/es/articles/360041080934). Los asientos automáticos no se borran en masa; uno por uno "si el origen lo permite" [ayuda].

## 5. Reglas de negocio y cálculos

### 5.1 Reglas generales del libro

| # | Regla | Fuente |
|---|---|---|
| R1 | Partida doble: en cada asiento, suma del debe = suma del haber, al centavo. Si no cierra, el comprobante se guarda igual y el asiento queda pendiente de reprocesar | [script] |
| R2 | Solo se imputa a cuentas hoja (imputables). Las carpetas no reciben asientos | [ayuda] |
| R3 | Una cuenta que no "admite asiento manual" solo la usan los automáticos | [ayuda] |
| R4 | No se crea, modifica ni elimina nada con fecha anterior a la fecha de restricción de carga. Alcance: compras, ventas, cobranzas, pagos, movimientos de stock, de fondos y de tesorería | [ayuda] |
| R5 | La contabilidad se lleva en ARS aunque el comprobante sea en USD: importe ARS = importe en moneda × tipo de cambio del comprobante | [ayuda] |
| R6 | El costo de la mercadería vendida se registra **junto con el asiento de cada venta**, valuado con el método elegido (PPP por defecto, o PEPS / UEPS). El método no se cambia una vez elegido | [ayuda] |
| R7 | Mercadería: entra por la cuenta compra del producto y sale por la cuenta mercadería; tienen que ser la misma cuenta | [ayuda] |
| R8 | Los asientos manuales solo tocan la contabilidad: no mueven cuenta corriente, caja, banco ni stock. Saldos iniciales de clientes y proveedores van como comprobante interno; de cajas y bancos, como movimiento de tesorería | [ayuda] |
| R9 | Centro de costo solo en cuentas de resultado | [ayuda] |
| R10 | Un ajuste por inflación por ejercicio; "Mercaderías" queda afuera (se ajusta a valor de reposición, a mano); índice de FACPCE | [ayuda] |
| R11 | Cierre: cierra cuentas patrimoniales y de resultado a la fecha de cierre del ejercicio, contra la cuenta configurada; la apertura se genera sola | [ayuda] |

### 5.2 Diseño propuesto: un motor de asientos por eventos

Este es **el contrato que tienen que cumplir todos los demás módulos** (01 a 06). Ningún módulo arma asientos por su cuenta: publica un evento y el motor contable decide las cuentas.

```text
apps/accounting/services.py

post_event(event: AccountingEvent) -> JournalEntry | None
reverse_event(source_key: str, reason: str, on_date: date) -> JournalEntry
reprocess(source_keys | filtros) -> ReprocessReport
```

`AccountingEvent` (dataclass inmutable):

| Campo | Tipo | Para qué |
|---|---|---|
| `event_type` | texto de una lista cerrada (tabla 5.4) | Elige la regla |
| `source_key` | texto único, por ejemplo `sales.invoice:1234` | Idempotencia: el mismo evento dos veces no duplica el asiento |
| `occurred_on` | fecha | Fecha contable; valida contra la fecha de restricción y el ejercicio |
| `description` | texto | Leyenda del asiento ("Factura B 0003-00001234 · Juan P.") |
| `currency`, `exchange_rate` | ARS/USD, decimal | R5. Para ARS, 1 |
| `components` | dict nombre → Decimal, en moneda del evento | Los importes con nombre: `net`, `vat_21`, `vat_10_5`, `perc_iibb`, `perc_iva`, `ret_iibb`, `ret_gan`, `total`, `cogs`, `fee`, etc. |
| `account_overrides` | dict rol → cuenta | Cuando la cuenta depende del caso: la cuenta de venta del producto, la cuenta de la caja o el banco usado, la cuenta de gasto elegida en la compra |
| `lines_by_cost_center` | lista opcional de (centro, componente, importe) | Para repartir resultados por centro (por ejemplo, una factura con líneas de canales distintos) |
| `cost_center` | FK opcional | Centro por defecto de todo el evento |
| `party` | cliente o proveedor opcional | Para el mayor auxiliar y los reportes |

Regla contable (`PostingRule`, configurable en la base, una por `event_type`): lista de líneas `(lado, rol, componente, signo)`. Ejemplo para `sale_invoice`: `(debe, deudores_por_ventas, total)`, `(haber, ventas, net)`, `(haber, iva_debito_fiscal, vat_21)`, `(haber, percepcion_iibb_a_depositar, perc_iibb)`, `(debe, cmv, cogs)`, `(haber, mercaderias, cogs)`. El rol se resuelve así: primero `account_overrides`, después la configuración por rol de la empresa (equivalente a "Configurar asientos automáticos"). Las líneas con importe 0 no se escriben.

Garantías del motor:

1. **Atómico con la operación.** El módulo llama a `post_event` dentro de la misma transacción que guarda la factura, el pago o el movimiento. Si el asiento falla por configuración (falta una cuenta), la operación **se guarda igual** y el evento queda en `PendingAccountingEvent` con el error, como hace Contabilium, para no frenar la venta. Si falla por R1 o R4, también queda pendiente y se avisa en el panel. [Decisión de diseño; ver pregunta P3.]
2. **Idempotente** por `source_key` + versión.
3. **Nunca se edita un asiento automático.** Si cambia la operación (anulación, NC, edición permitida), se genera un contraasiento con la misma fecha de la corrección y un asiento nuevo. Reprocesar = contraasiento + asiento con la configuración actual, solo en períodos abiertos.
4. **Redondeo.** Cada componente se redondea a 2 decimales (half-up) antes de armar las líneas; si por conversión de moneda queda una diferencia de centavos, va a la cuenta `redondeo` (resultado). Máximo tolerado: 0,05 por asiento; si es mayor, error R1.
5. **Sin contabilidad activa, no hace nada** (flag `ACCOUNTING_ENABLED` en la configuración). Así los módulos pueden publicar eventos desde ya.

### 5.3 Cuentas por rol (equivalente a "Configurar asientos automáticos")

| Sección Contabilium | Roles nuestros |
|---|---|
| Ventas | `deudores_por_ventas`, `deudores_mercado_libre`, `ventas` (por defecto; el producto o el canal pueden pisarlo), `devoluciones_sobre_ventas`, `iva_debito_fiscal`, `intereses_ganados`, `anticipos_de_clientes` |
| Compras | `proveedores`, `iva_credito_fiscal`, `mercaderias` (cuenta compra), `gasto_por_defecto`, `anticipos_a_proveedores` |
| Stock | `cmv`, `mercaderias` (cuenta mercadería), `faltantes_de_inventario`, `sobrantes_de_inventario`, `mercaderia_danada` |
| Entidades, Cajas y Cheques | una cuenta por caja y por entidad (se crea sola al crear la caja), `valores_a_depositar`, `cheques_diferidos_emitidos`, `cheques_rechazados`, `diferencias_de_caja`, `gastos_bancarios`, `impuesto_debitos_creditos` |
| Percepciones | `percepcion_iva_sufrida`, `percepcion_iibb_sufrida` (por jurisdicción), `percepcion_iibb_a_depositar` (por jurisdicción) |
| Retenciones | `retencion_iibb_sufrida`, `retencion_ganancias_sufrida`, `retencion_iva_sufrida`, `retencion_ganancias_a_depositar`, `retencion_iibb_a_depositar` |
| Diferencias por tipo de cambio | `diferencia_de_cambio_positiva`, `diferencia_de_cambio_negativa` |
| Cierres contables | `resultado_del_ejercicio`, `resultados_no_asignados` |
| Ajuste por inflación | `recpam`, `ajuste_de_capital` |
| (nuevo, Deutsch) | `ml_cargos_a_documentar` (puente para comisiones y envíos que ML descuenta antes de facturarlos), `redondeo` |

### 5.4 Asientos tipo por operación, con ejemplo

Números inventados. IVA 21 % salvo aclaración. "Ej." = ejemplo numérico.

| # | `event_type` | Debe | Haber | Ejemplo | Fuente |
|---|---|---|---|---|---|
| 1 | `sale_invoice` (factura B a consumidor final, local) | Deudores por ventas (total) · CMV (costo) | Ventas (neto) · IVA débito fiscal (IVA) · Mercaderías (costo) | Ej. 1 | [ayuda] (CMV con la venta), [inferido] cuentas |
| 2 | `sale_invoice` (factura A a mayorista con percepción IIBB) | Deudores por ventas (total) · CMV | Ventas · IVA DF · Percepción IIBB a depositar · Mercaderías | Ej. 2 | [inferido] |
| 3 | `sale_invoice` (venta Mercado Libre) | Deudores Mercado Libre (total) · CMV | Ventas · IVA DF · Mercaderías | Ej. 3a | [inferido] |
| 4 | `marketplace_settlement` (ML / Mercado Pago libera el dinero) | Mercado Pago (neto cobrado) · ML cargos a documentar (comisión + envío con IVA) | Deudores Mercado Libre (total) | Ej. 3b | [inferido] |
| 5 | `purchase_invoice` de ML (factura mensual de comisiones y envíos) | Comisiones de venta · Costo de envíos · IVA crédito fiscal | ML cargos a documentar | Ej. 3c | [inferido] |
| 6 | `sale_credit_note` (devolución) | Devoluciones sobre ventas (neto) · IVA DF · Mercaderías (costo, si vuelve apta) | Deudores (total) · CMV (costo) | Ej. 4 | [inferido] |
| 7 | `sale_debit_note` (interés por mora) | Deudores (total) | Intereses ganados · IVA DF | Ej. 5 | [inferido] |
| 8 | `customer_receipt` (cobranza) | Caja / Banco / Mercado Pago (por medio) · Retenciones sufridas · Valores a depositar (cheques) | Deudores por ventas | Ej. 6 y 7 | [script] cobranzas valida debe = haber |
| 9 | `customer_advance` y su aplicación | Banco | Anticipos de clientes; al aplicar: Anticipos / Deudores | Ej. 8 | [inferido] |
| 10 | `purchase_invoice` (mercadería) | Mercaderías (neto, cuenta compra del producto) · IVA CF · Percepciones sufridas | Proveedores (total) | Ej. 9 | [ayuda] (cuenta compra) |
| 11 | `purchase_invoice` (gasto o servicio) | Cuenta de gasto elegida en la compra (con centro de costo) · IVA CF | Proveedores | Ej. 10 | [pantalla] campo cuenta y centro en compras |
| 12 | `supplier_payment` | Proveedores | Banco / Caja / Cheques diferidos emitidos · Retenciones a depositar | Ej. 11 | [script] pagos valida debe = haber |
| 13 | `cash_movement` (ingreso o egreso de caja sin comprobante) | Egreso: cuenta elegida (centro) / Ingreso: Caja | Egreso: Caja / Ingreso: cuenta elegida | Ej. 12 | [script] caja manda `IDPlanDeCuenta` y centro |
| 14 | `funds_transfer` (movimiento de fondos) | Cuenta destino | Cuenta origen | Ej. 13 | [script] origen ≠ destino |
| 15 | `bank_movement` (gastos e impuestos bancarios) | Gastos bancarios · IVA CF · Imp. débitos y créditos | Banco | Ej. 14 | [inferido] |
| 16 | `cheque_status` (acreditado, rechazado) | Acreditado: Banco / Rechazado: Cheques rechazados | Acreditado: Valores a depositar / Rechazado: Valores a depositar | Ej. 7 | [ayuda] solo el acreditado genera asiento |
| 17 | `stock_adjustment` (faltante, sobrante, rotura) | Faltante: Faltantes de inventario / Sobrante: Mercaderías | Faltante: Mercaderías / Sobrante: Sobrantes de inventario | Ej. 15 | [ayuda] casilla "Crear asientos automáticos" |
| 18 | `stock_transfer` (entre depósitos) | sin asiento (misma cuenta) | | | [inferido] |
| 19 | `cash_close_difference` (cierre de caja o turno) | Faltante: Diferencias de caja / Sobrante: Caja | Faltante: Caja / Sobrante: Diferencias de caja | Ej. 16 | [ayuda] "Diferencias de caja" |
| 20 | `fx_difference` (al cancelar un comprobante en USD) | Proveedores o Banco · Diferencia de cambio negativa | Banco o Deudores · Diferencia de cambio positiva | Ej. 17 | [ayuda] sección "Diferencias por tipo de cambio" |
| 21 | `vat_settlement` (cierre mensual de IVA, opcional) | IVA DF | IVA CF · Percepciones IVA sufridas · IVA a pagar | Ej. 18 | [inferido], no figura en la ayuda |
| 22 | `fiscal_year_close` / `fiscal_year_open` | Cuentas de ingreso; en apertura, activo | Cuentas de gasto y Resultado del ejercicio; en apertura, pasivo y PN | Ej. 19 | [ayuda] |
| 23 | `manual_entry` | lo que cargue el contador | | | [ayuda] |

**Ej. 1 · Factura B local.** Dos remeras a $60.500 c/u, total $121.000. Neto = 121.000 / 1,21 = 100.000; IVA = 21.000. Costo PPP $22.500 c/u → CMV 45.000. Centro: Local.

| Cuenta | Debe | Haber |
|---|---:|---:|
| Deudores por ventas | 121.000 | |
| Ventas – Local | | 100.000 |
| IVA débito fiscal | | 21.000 |
| Costo de mercadería vendida (CC Local) | 45.000 | |
| Mercaderías | | 45.000 |
| **Total** | **166.000** | **166.000** |

**Ej. 2 · Factura A mayorista con percepción IIBB 3 % sobre el neto.** Neto 200.000; IVA 42.000; percepción 6.000; total 248.000; costo 90.000.

| Cuenta | Debe | Haber |
|---|---:|---:|
| Deudores por ventas | 248.000 | |
| Ventas – Mayorista | | 200.000 |
| IVA débito fiscal | | 42.000 |
| Percepción IIBB a depositar (Córdoba) | | 6.000 |
| CMV (CC Mayorista) | 90.000 | |
| Mercaderías | | 90.000 |

**Ej. 3 · Venta en Mercado Libre en tres pasos.** Factura B por 121.000 (neto 100.000, IVA 21.000), costo 45.000. ML descuenta comisión 13.000 + IVA 2.730 y envío a cargo del vendedor 5.000 + IVA 1.050 (21.780 en total) y libera 99.220.

3a (factura): Deudores Mercado Libre 121.000 / Ventas – Online 100.000, IVA DF 21.000; CMV 45.000 / Mercaderías 45.000.

3b (liquidación):

| Cuenta | Debe | Haber |
|---|---:|---:|
| Mercado Pago | 99.220 | |
| ML cargos a documentar | 21.780 | |
| Deudores Mercado Libre | | 121.000 |

3c (llega la factura mensual de ML):

| Cuenta | Debe | Haber |
|---|---:|---:|
| Comisiones de venta (CC Online) | 13.000 | |
| Costo de envíos (CC Online) | 5.000 | |
| IVA crédito fiscal | 3.780 | |
| ML cargos a documentar | | 21.780 |

Si Mercado Pago además retiene IIBB (SIRCREB u otros regímenes), esa parte va al debe en "Retención IIBB sufrida" y baja lo cobrado. Nuestro sistema ya tiene `SalesLine.channel_fee` y `Shipment.seller_cost` para armar 3b.

**Ej. 4 · Nota de crédito por devolución de una remera** (de la factura del Ej. 1): neto 20.000, IVA 4.200, total 24.200, costo 9.000 (PPP vigente al momento de la venta).

| Cuenta | Debe | Haber |
|---|---:|---:|
| Devoluciones sobre ventas (CC Local) | 20.000 | |
| IVA débito fiscal | 4.200 | |
| Deudores por ventas | | 24.200 |
| Mercaderías (vuelve apta) | 9.000 | |
| CMV | | 9.000 |

Si vuelve dañada (`SalesLine.condition = damaged`), en vez de "Mercaderías" va al debe "Mercadería dañada" (pérdida), o se da de alta y se baja enseguida con un `stock_adjustment`. Decisión del contador (P6).

**Ej. 5 · Nota de débito por interés de mora** a un mayorista: neto 10.000, IVA 2.100. Deudores 12.100 / Intereses ganados 10.000, IVA DF 2.100.

**Ej. 6 · Cobranza mixta** de la factura del Ej. 1: 50.000 en efectivo y 71.000 por transferencia. Caja 50.000, Banco 71.000 / Deudores 121.000.

**Ej. 7 · Cobranza con retenciones y cheque** de la factura del Ej. 2 (248.000): el cliente retiene IIBB 4.000 y Ganancias 2.000, paga 162.000 por transferencia y 80.000 con un cheque de tercero.

| Cuenta | Debe | Haber |
|---|---:|---:|
| Banco | 162.000 | |
| Valores a depositar | 80.000 | |
| Retención IIBB sufrida | 4.000 | |
| Retención Ganancias sufrida | 2.000 | |
| Deudores por ventas | | 248.000 |

Acreditación del cheque: Banco 80.000 / Valores a depositar 80.000. Si lo rechazan: Cheques rechazados 80.000 / Valores a depositar 80.000 (y el saldo vuelve a reclamarse al cliente).

**Ej. 8 · Anticipo (saldo a favor) de un mayorista** de 50.000 por transferencia: Banco 50.000 / Anticipos de clientes 50.000. Al aplicarlo a una factura: Anticipos de clientes 50.000 / Deudores 50.000. Es lo que hoy es `CustomerBalance` en `apps/wholesale`.

**Ej. 9 · Compra de mercadería** con factura A: neto 300.000, IVA 63.000, percepción IVA 9.000, percepción IIBB 6.000, total 378.000.

| Cuenta | Debe | Haber |
|---|---:|---:|
| Mercaderías | 300.000 | |
| IVA crédito fiscal | 63.000 | |
| Percepción IVA sufrida | 9.000 | |
| Percepción IIBB sufrida | 6.000 | |
| Proveedores | | 378.000 |

**Ej. 10 · Compra de un servicio** (agencia de publicidad): neto 50.000, IVA 10.500. Publicidad (CC Online) 50.000, IVA CF 10.500 / Proveedores 60.500.

**Ej. 11 · Pago al proveedor del Ej. 9** con retención de Ganancias 6.000 (solo si Deutsch es agente de retención, P8): Proveedores 378.000 / Banco 372.000, Retención Ganancias a depositar 6.000.

**Ej. 12 · Egreso de caja sin comprobante**, artículos de limpieza 5.000: Gastos de limpieza (CC Local) 5.000 / Caja 5.000.

**Ej. 13 · Depósito del efectivo en el banco**, 100.000: Banco 100.000 / Caja 100.000.

**Ej. 14 · Gastos bancarios del mes**: comisión 1.000 + IVA 210 e impuesto a los débitos y créditos 600. Gastos bancarios 1.000, IVA CF 210, Imp. débitos y créditos 600 / Banco 1.810.

**Ej. 15 · Faltante en el recuento**: 3 buzos a costo PPP 4.000 = 12.000. Faltantes de inventario (CC Local) 12.000 / Mercaderías 12.000.

**Ej. 16 · Cierre de turno con faltante**: esperado 200.000, contado 199.500. Diferencias de caja 500 / Caja 500.

**Ej. 17 · Diferencia de cambio en una compra en dólares.** Factura por USD 1.000 con TC 1.000 → Proveedores 1.000.000 (asiento como el Ej. 9 pero en ARS convertidos). Se paga cuando el TC es 1.050:

| Cuenta | Debe | Haber |
|---|---:|---:|
| Proveedores | 1.000.000 | |
| Diferencia de cambio negativa | 50.000 | |
| Banco | | 1.050.000 |

Fórmula: diferencia = importe USD cancelado × (TC de cancelación − TC del comprobante). Positiva en créditos si el TC sube; negativa en deudas si el TC sube. Pagos parciales: se calcula sobre la parte cancelada. [inferido] Contabilium tiene la sección de cuentas, pero la ayuda no explica el cálculo; además, si el pago es en la misma moneda que el comprobante, la conversión de cobranzas y pagos usa el TC cargado en la pantalla [script].

**Ej. 18 · Cierre de IVA del mes** (opcional, P9): DF 400.000; CF 250.000; percepciones IVA sufridas 9.000. IVA DF 400.000 / IVA CF 250.000, Percepción IVA sufrida 9.000, IVA a pagar 141.000.

**Ej. 19 · Cierre del ejercicio** (resumen): Ventas 10.000.000 (saldo acreedor), CMV 4.500.000 y gastos 3.000.000 (saldos deudores). Ventas 10.000.000 / CMV 4.500.000, Gastos 3.000.000, Resultado del ejercicio 2.500.000. Después, un asiento que cierra activo contra pasivo y PN, y la apertura del día siguiente que lo invierte.

### 5.5 Costo de mercadería vendida (PPP)

Fórmula del promedio ponderado móvil, por variante:

`PPP nuevo = (stock actual × PPP actual + cantidad comprada × costo unitario de compra) / (stock actual + cantidad comprada)`

Ej.: 10 remeras a 20.000 y entra una compra de 10 a 25.000 → (200.000 + 250.000) / 20 = 22.500. La venta de 2 remeras del Ej. 1 tiene CMV 2 × 22.500 = 45.000.

Reglas: el costo unitario de compra es el **neto sin IVA** (el IVA es crédito fiscal), más los gastos de importación si los hay (P10). Las devoluciones de clientes vuelven al PPP del momento de la venta. Los ajustes positivos sin costo informado entran al PPP actual. Contabilium deja elegir PEPS o UEPS; proponemos solo PPP (ver sección 10).

### 5.6 Centros de costo

- Dos niveles, como Contabilium: centro (Local, Online, Mayorista, General) e ítem.
- **Asignación automática por canal** (nuevo respecto de Contabilium, donde se elige a mano): `Channel` → centro. Mostrador → Local; Mercado Libre y Tiendanube → Online; mayorista → Mayorista; lo que no tiene canal → General. Se puede pisar a mano.
- Solo se guarda en líneas de cuentas de resultado (R9). Las líneas patrimoniales (deudores, caja, IVA) quedan sin centro.
- Reporte "Ingresos vs Egresos por CC": por centro, suma de haber menos debe de cuentas de ingreso (Ingresos) y debe menos haber de cuentas de egreso (Egresos); Saldo = Ingresos − Egresos. Con "Incluir IVA" en Contabilium se suman los importes con IVA [script, parámetro `IncluirIVA`]; en nuestro libro el IVA nunca va a resultado, así que esa casilla no aplica si el reporte sale del libro.

Ej. de diciembre: Local ingresos 3.000.000, egresos 2.100.000, saldo 900.000; Online 7.000.000 / 5.600.000 / 1.400.000; Mayorista 2.000.000 / 1.500.000 / 500.000; General 0 / 800.000 / −800.000.

### 5.7 Multimoneda

| Regla | Detalle | Fuente |
|---|---|---|
| Moneda principal ARS, secundaria USD opcional | La contabilidad, los reportes impositivos y los asientos siempre en ARS | [ayuda] |
| Tipo de cambio global | ARS por 1 USD; actualización automática diaria 07:00 con el oficial o carga manual; se guarda historial por día | [ayuda] |
| TC por comprobante | Se propone el global del día; se puede editar. Facturas a ARCA en USD informan moneda y cotización | [ayuda], [script] |
| Productos en USD | Precio en USD; a los canales (ML, Tiendanube) se les informa en ARS al TC global | [ayuda] |
| Cajas y bancos | Una moneda por caja; no se mezclan | [ayuda] |
| Conversión en cobranzas y pagos | Si la moneda del comprobante difiere de la del pago: importe en moneda del pago = importe × TC (de USD a ARS) o ÷ TC (de ARS a USD) | [script] `cobranzas.js`, `pagos.js` |
| Diferencia de cambio | Ver Ej. 17 | [ayuda] sección; cálculo [inferido] |
| Cambio masivo de moneda de productos | Irreversible, borra el historial de precios | [script], [ayuda] |

Deutsch hoy no usa USD (moneda secundaria deshabilitada) [pantalla].

### 5.8 Estados contables (marco normativo)

La consigna pedía las **Resoluciones Técnicas 8 y 9 de FACPCE** (normas generales y particulares de exposición contable). Ojo: **la RT 54 (Norma Unificada Argentina de Contabilidad) las derogó** y absorbió sus reglas de presentación; está vigente según la adopción de cada consejo profesional (Deutsch tributa en Córdoba: confirmar con el contador qué texto aplica el CPCE de Córdoba, P1). Enlaces:

- RT 8 (histórica): [ficha en el portal del CPCECABA](https://trivia.consejo.org.ar/ficha/519374-resolucion_tecnica_facpce_n_8._normas_generales_de_exposicion_contable).
- RT 54 y su texto ordenado: [micrositio del CPCECABA](https://consejo.org.ar/micrositios-profesionales/rt-54-norma-unificada-argentina-de-contabilidad/estructura-y-principales-consideraciones), [texto ordenado en PDF](https://consejo.org.ar/storage/attachments/RT%2054%20-(TO).pdf-5Y0IC9D53o.pdf), [índice de RT vigentes](https://consejo.org.ar/herramientas-profesionales/normas-profesionales/actuacion-profesional-del-contador-publico/contabilidad).
- Índices para ajuste por inflación: [FACPCE](https://www.facpce.org.ar).

Lo que nos importa para el software (estable entre RT 9 y RT 54) [inferido, a validar por el contador]:

- **Estado de situación patrimonial (balance general):** Activo corriente / no corriente; Pasivo corriente / no corriente; Patrimonio neto. Corriente = se realiza o vence dentro de los 12 meses del cierre. Rubros del activo: Caja y bancos, Inversiones, Créditos por ventas, Otros créditos, Bienes de cambio, Bienes de uso, Intangibles. Pasivo: Deudas comerciales, bancarias y financieras, remuneraciones y cargas sociales, cargas fiscales, anticipos de clientes, otras; Previsiones.
- **Estado de resultados:** Ventas netas − Costo de ventas = Resultado bruto; − Gastos de comercialización; − Gastos de administración; ± Resultados financieros y por tenencia (incluye diferencia de cambio y RECPAM); ± Otros ingresos y egresos; − Impuesto a las ganancias = Resultado del ejercicio.
- Columnas comparativas con el ejercicio anterior; moneda homogénea si corresponde ajustar por inflación.
- Por eso cada cuenta del plan lleva un **rubro de exposición** (dónde suma en el balance o el estado de resultados) además de su código.

### 5.9 Plan de cuentas modelo (pyme comercial de indumentaria deportiva)

Propuesta para discutir con el contador. Las cuentas con hijos son carpetas (no imputables); las que no tienen hijos son imputables. Rubro de exposición entre corchetes. RECPAM (4.4) puede dar positivo o negativo; Contabilium la crea con ese código [ayuda].

```text
1 ACTIVO
1.1 Activo corriente
1.1.01 Caja y bancos                                   [Caja y bancos]
  1.1.01.01 Caja local (pesos)
  1.1.01.02 Caja chica
  1.1.01.03 Banco cuenta corriente
  1.1.01.04 Mercado Pago
  1.1.01.05 Pago Nube
  1.1.01.06 Valores a depositar
1.1.02 Créditos por ventas                             [Créditos por ventas]
  1.1.02.01 Deudores por ventas
  1.1.02.02 Deudores Mercado Libre
  1.1.02.03 Deudores Tiendanube / pasarelas
  1.1.02.04 Cheques rechazados
  1.1.02.05 Previsión para incobrables (regularizadora)
1.1.03 Otros créditos                                  [Otros créditos]
  1.1.03.01 IVA crédito fiscal
  1.1.03.02 IVA saldo a favor
  1.1.03.03 Percepción IVA sufrida
  1.1.03.04 Percepción IIBB sufrida
  1.1.03.05 Retención IIBB sufrida
  1.1.03.06 Retención Ganancias sufrida
  1.1.03.07 ML cargos a documentar
  1.1.03.08 Anticipos a proveedores
1.1.04 Bienes de cambio                                [Bienes de cambio]
  1.1.04.01 Mercaderías de reventa
  1.1.04.02 Mercadería en tránsito / importaciones en curso
1.2 Activo no corriente
1.2.01 Bienes de uso                                   [Bienes de uso]
  1.2.01.01 Instalaciones
  1.2.01.02 Muebles y útiles
  1.2.01.03 Equipos de computación
  1.2.01.04 Amortizaciones acumuladas (regularizadora)
2 PASIVO
2.1 Pasivo corriente
2.1.01 Deudas comerciales                              [Deudas comerciales]
  2.1.01.01 Proveedores
  2.1.01.02 Cheques diferidos emitidos
  2.1.01.03 Anticipos de clientes
2.1.02 Cargas fiscales                                 [Cargas fiscales]
  2.1.02.01 IVA débito fiscal
  2.1.02.02 IVA a pagar
  2.1.02.03 IIBB a pagar
  2.1.02.04 Percepción IIBB a depositar
  2.1.02.05 Retenciones a depositar
  2.1.02.06 Impuesto a las ganancias a pagar
2.1.03 Remuneraciones y cargas sociales                [Remuneraciones y cargas sociales]
  2.1.03.01 Sueldos a pagar
  2.1.03.02 Cargas sociales a pagar
2.1.04 Deudas bancarias y financieras                  [Deudas bancarias]
  2.1.04.01 Préstamos bancarios
  2.1.04.02 Tarjetas de crédito a pagar
3 PATRIMONIO NETO
  3.1 Capital social
  3.2 Ajuste de capital
  3.3 Reserva legal
  3.4 Resultados no asignados
  3.5 Resultado del ejercicio
4 INGRESOS
4.1 Ventas                                             [Ventas netas]
  4.1.01 Ventas – Local
  4.1.02 Ventas – Online (ML y Tiendanube)
  4.1.03 Ventas – Mayorista
  4.1.04 Devoluciones y bonificaciones sobre ventas (regularizadora)
4.2 Otros ingresos                                     [Otros ingresos]
  4.2.01 Sobrantes de inventario
  4.2.02 Sobrantes de caja
4.3 Resultados financieros positivos                   [Resultados financieros]
  4.3.01 Intereses ganados
  4.3.02 Diferencia de cambio positiva
4.4 RECPAM                                             [Resultados financieros]
5 EGRESOS
5.1 Costo de mercadería vendida                        [Costo de ventas]
5.2 Gastos de comercialización                         [Gastos de comercialización]
  5.2.01 Comisiones de venta (ML, Tiendanube, pasarelas)
  5.2.02 Costo de envíos
  5.2.03 Publicidad y marketing
  5.2.04 Packaging y embalaje
  5.2.05 Ingresos brutos
5.3 Gastos de administración                           [Gastos de administración]
  5.3.01 Sueldos y jornales
  5.3.02 Cargas sociales
  5.3.03 Alquileres
  5.3.04 Servicios (luz, gas, internet, teléfono)
  5.3.05 Honorarios profesionales
  5.3.06 Software y sistemas
  5.3.07 Gastos de limpieza y librería
  5.3.08 Amortizaciones
5.4 Gastos financieros                                 [Resultados financieros]
  5.4.01 Gastos bancarios
  5.4.02 Impuesto a los débitos y créditos bancarios
  5.4.03 Intereses perdidos
  5.4.04 Diferencia de cambio negativa
5.5 Otros egresos                                      [Otros egresos]
  5.5.01 Faltantes de inventario
  5.5.02 Mercadería dañada
  5.5.03 Diferencias de caja
  5.5.04 Deudores incobrables
  5.5.05 Redondeo
5.6 Impuesto a las ganancias                           [Impuesto a las ganancias]
```

Alternativa a discutir: una sola cuenta "Ventas" y el canal solo como centro de costo. Recomendación: **una cuenta por canal** si el contador quiere verlo en el estado de resultados; si no, una sola cuenta y el canal en el centro de costo (menos cuentas, mismo reporte).

## 6. Llamadas al servidor

Ninguna de estas se llamó salvo las marcadas GET (se leyeron). Las POST y DELETE se identificaron leyendo los scripts.

| Método | Verbo | Qué hace | Qué toca | Fuente |
|---|---|---|---|---|
| `comprobantese.aspx/GenerarAsientosContables` `{id}` | POST | Genera el asiento de la factura recién guardada (solo si `hdnUsaPlanCorporativo = 1`) | Libro diario | [script] `comprobantes.js` |
| `/modulos/tesoreria/cajase.aspx/GenerarAsientosContables` `{id}` | POST | Ídem para un movimiento de caja | Libro diario | [script] `caja.js` |
| `cajase.aspx/guardar` | POST | Guarda el movimiento de caja: concepto (centro), importe, tipo Ingreso/Egreso, medio, ticket, `IDPlanDeCuenta`, caja, moneda, `tipoDeCambio` | Caja; después asiento | [script] |
| `cobranzase.aspx` y `pagose.aspx` (guardar) | POST | Generan el asiento dentro del guardado; si debe ≠ haber, avisan y guardan sin asiento | Cuenta corriente, tesorería, libro | [script] |
| `comprase.aspx` (guardar) | POST | Manda `idCategoria` (centro), `idPlanDeCuenta`, `tipoDeCambio` | Compras, libro | [script] |
| `MovimientoDeFondose.aspx` (guardar) | POST | Manda `idCuentaOrigen`, `idCuentaDestino` (`CAJA_x` / `BANCO_x`), `idCategoria`, `tipoDeCambio` | Tesorería, libro | [script] |
| `/modulos/contabilidad/asientosPendientes.aspx/reprocesarPorID` `{tipo, id}` | POST | Reprocesa el asiento de un comprobante | Libro | [script] `common.js` |
| `/modulos/reportes/LibroMayor.aspx/ObtenerAsiento` `{tipo, id}` | POST (lectura) | Devuelve fecha, leyenda e id del asiento de un comprobante (tipos: Ventas, Cobranzas, Compras, Pagos) | — | [script] |
| `LibroMayor.aspx/getResultsLibroMayorAsientoDetalle` `{idAsiento}` | POST (lectura) | Devuelve las líneas del asiento en HTML | — | [script] |
| `/common.aspx/ObtenerUltimaCuentaContableCliente` | POST | Última cuenta contable usada con ese proveedor (precarga en compras) | — | [script] `compras.js` |
| `/common.aspx/ObtenerUltimaCategoriaComprobanteCliente` | POST | Último centro de costo usado con ese proveedor | — | [script] |
| `/common.aspx/obtenerCategorias` | **GET** (leído) | Centros de costo en formato grupo → ítems para los selects | — | [script], [pantalla] |
| `/common.aspx/ObtenerCentrosCostosN2?idCentroCostoN1=` | POST/GET | Ítems de un centro | — | [script] |
| `/api/categorias/ObtenerCentrosCostos` | **GET** (leído) | Árbol de centros: `[{id, text, slug, children:[{id, text, slug}]}]` | — | [pantalla] |
| `/api/categorias/ObtenerConfiguracionUsuario` | **GET** (leído) | ¿Usar centros en ventas? (Deutsch: `false`) | — | [pantalla] |
| `/api/categorias/ValidarPlanDeUsuario` | **GET** (leído) | ¿El plan permite centros? (Deutsch: `true`) | — | [pantalla] |
| `/api/categorias/GuardarItem` `{nivel, idPadre, nombre}` | POST | Alta de centro (nivel 1) o ítem (nivel 2) | Centros | [script] |
| `/api/categorias/EditarItem` `{id, nombre}` | POST | Renombrar | Centros | [script] |
| `/api/categorias/RemoverItem?idItem=` / `RemoverCat?idCat=` | DELETE | Borrar ítem o centro (falla si tiene hijos o movimientos) | Centros | [script] |
| `/api/categorias/HabilitarDN?check=` | POST | Prende o apaga "usar centros en ventas" | Configuración | [script] |
| `/modulos/miCuenta/fechasCierre.aspx/guardar` `{fechaCierreContable, fechaLimiteCarga}` | POST | Guarda las dos fechas | Configuración | [script] `configuracionImpositiva.js` |
| `/common.aspx/GetLogTipoDeCambioGlobal` | POST (lectura) | Última vez que se actualizó el TC global | — | [script] |
| `/common.aspx/ActualizarTipoDeCambioGlobal` `{tipoDeCambio}` | POST | Cambia el TC global; opcionalmente dispara la sincronización de todas las integraciones | Precios en canales | [script] |
| `comprobantese.aspx/actualizarTipoDeCambio` | POST | Trae el TC para la factura en curso | — | [script] |
| `conceptos.aspx/cambiarMonedaConceptos` `{tipoDeCambio}` | POST | Pasa todos los productos a la moneda secundaria y borra historiales de precio | Productos, precios | [script] |
| Reportes por CC: `compras-por-categoria.aspx/obtenerCompras`, `compras-por-categoria-mensual.aspx/getResults`, `IngresosEgresosCategorias.aspx/getResults` y `/getDetail` | POST (lectura) | Parámetros: `desde`, `hasta` (o `anio`), `incluirCot`, `idMoneda`, `incluirIva`, y en el detalle `tipo` (ingreso o egreso) | — | [script] |

## 7. Permisos

| Permiso en Contabilium | Qué gobierna | Fuente |
|---|---|---|
| Uno por ítem del menú Contabilidad (`data-formulario`: plandecuentas, LibroDiario, LibroDiarioCopiativo, LibroMayor, BalanceGeneral, asientosManuales, EstadoResultado, modificar cuentas, asientos pendientes) | Ver y usar cada pantalla. Sin permiso o sin plan, el ítem queda gris con el texto "No tienes permisos para acceder a esta sección" | [pantalla] |
| Importación masiva de plan de cuentas y de asientos (`importar`) | "la gestión masiva de plan de cuentas" / "de asientos contables" | [pantalla] |
| Mi cuenta → Configuración (centros de costos, fechas de cierre, moneda) | Solo perfiles con acceso a la configuración de la empresa (Deutsch entra como Administrador) | [pantalla], [inferido] |
| Plan | La contabilidad requiere plan Full o superior; centros de costos y moneda secundaria, desde Pro | [ayuda] |

Permisos propuestos para nosotros (Django, `apps/accounting`):

| Permiso | Quién |
|---|---|
| `view_ledger` (diario, mayor, balance, resultados, reportes por CC) | Dueños, contador |
| `add_manual_entry` / `delete_manual_entry` | Contador |
| `change_posting_rules` (cuentas por rol, plan de cuentas) | Contador |
| `reprocess_entries` | Contador |
| `close_period` (fecha de restricción, cierre de ejercicio) | Contador y un dueño |
| `change_exchange_rate` | Administración |
| `manage_cost_centers` | Administración |

Todas las acciones de estos permisos se auditan con `apps/audit` (quién, cuándo, antes y después).

## 8. Efectos en otros módulos

Este módulo **no mueve** stock, caja ni cuenta corriente: los **escucha**. Cada módulo tiene que publicar estos eventos con estos componentes (contrato de la sección 5.2):

| Módulo (documento) | Eventos que publica | Componentes obligatorios | Cuentas que aporta (`account_overrides`) | Centro de costo |
|---|---|---|---|---|
| Facturación (01) | `sale_invoice`, `sale_credit_note`, `sale_debit_note` | `net` por alícuota, `vat_21`, `vat_10_5`, `perc_iibb` (por jurisdicción), `total`, `cogs` | `ventas` por línea (del producto o del canal) | Del canal o elegido por línea |
| Circuito comercial (02) | ninguno (presupuestos, órdenes y remitos no son contables) | | | |
| Cobranzas (03) | `customer_receipt`, `customer_advance`, `advance_applied` | importe por medio de cobro, `ret_iibb`, `ret_gan`, `ret_iva`, cheques | cuenta de cada caja o entidad | no |
| Compras y pagos (04) | `purchase_invoice`, `purchase_credit_note`, `supplier_payment` | `net` por alícuota, `vat_*`, `perc_iva`, `perc_iibb`, `total`; en pagos: medios, `ret_*` a depositar | cuenta de gasto o mercadería por línea | Sí (por compra o línea) |
| Tesorería y POS (05) | `cash_movement`, `funds_transfer`, `bank_movement`, `cheque_status`, `cash_close_difference` | importe, origen, destino | cuenta de caja o entidad, contrapartida elegida | Sí en movimientos con contrapartida de resultado |
| Inventario (06) | `stock_adjustment` (con su costo); `stock_transfer` no genera asiento | cantidad × costo PPP | — | Sí (depósito → centro) |
| Integraciones ML / Tiendanube | `marketplace_settlement` (liquidación de Mercado Pago, Pago Nube) | bruto, comisión, envío, retenciones, neto | Mercado Pago / Pago Nube | Online |
| Configuración (08) | cambio de TC global (no genera asiento); fecha de restricción (bloquea a todos) | | | |

Efecto inverso: la **fecha de restricción de carga** que se define acá bloquea crear, editar o anular en todos los módulos de la tabla. Cada módulo tiene que llamar `accounting.locks.assert_open(fecha)` antes de guardar (también cuando la contabilidad está apagada, porque Contabilium la aplica igual a Deutsch sin módulo contable [pantalla]).

**Costo de la mercadería.** Para que facturación publique `cogs`, inventario tiene que llevar costo PPP por variante (hoy no existe). Es requisito previo del asiento de venta completo; mientras no exista, el evento se publica sin `cogs` y el CMV queda pendiente (se reprocesa cuando haya costo).

## 9. Comparación con nuestro sistema

Hoy no hay contabilidad, centros de costo ni tipo de cambio. Los montos son `Decimal(14,2)` (`apps/core/models.py: money_field`) y casi todo es ARS.

| Funcionalidad | Estado | Dónde / qué hacer |
|---|---|---|
| Plan de cuentas (árbol, imputables, rubro de exposición) | Nuevo | `apps/accounting/models.py: Account` (código único, nombre único, padre, tipo, imputable, admite manual, rubro, activa). Carga inicial con el plan modelo de 5.9 por comando o migración de datos |
| Cuentas por rol | Nuevo | `AccountRole` (rol → cuenta) + `PostingRule` / `PostingRuleLine` por `event_type` |
| Asientos y líneas | Nuevo | `JournalEntry` (número correlativo por ejercicio, fecha, leyenda, `source_key` único, origen, estado posted/reversed, `reverses` FK, moneda, TC) y `JournalLine` (cuenta, debe, haber, centro, importe en moneda original). Restricción en base: debe = haber por asiento (chequeo en el servicio + test) |
| Motor de eventos | Nuevo | `apps/accounting/services.py: post_event / reverse_event / reprocess`, `PendingAccountingEvent` para los que fallan. Encaja con la cola Procrastinate del ADR 0001 para reprocesos largos |
| Asientos manuales y modelo | Nuevo | Formulario HTMX con líneas; modelo = `JournalTemplate` |
| Libro diario, mayor, balance de sumas y saldos | Nuevo | Vistas y exportación a Excel con `apps/reports/excel.py` (ya existe) |
| Balance general y estado de resultados | Nuevo | Consultas por rubro de exposición; comparativo con ejercicio anterior |
| Cierre y apertura de ejercicio | Nuevo | Acción del contador; genera dos asientos con `source_key` del ejercicio |
| Ajuste por inflación | Descarte inicial | Ver sección 10 |
| Fecha de restricción de carga | Nuevo, transversal | `apps/accounting/locks.py: assert_open(date)`; los servicios de ventas, inventario, mayorista y futuros lo llaman. Valor en una tabla de configuración |
| Centros de costo | Nuevo | `CostCenter` (2 niveles, nombre, slug, orden, activo; no se borra si tiene movimientos). Mapa `Channel` → centro (`apps/integrations/models.py: Channel`, por `code`). Cargar Local, Online, Mayorista y General como en Contabilium |
| Reportes por CC (egresos, egresos mensuales, ingresos vs egresos) | Nuevo | En `apps/reports` sobre `JournalLine`. Mientras no haya libro, una versión "operativa" sobre ventas por canal ya sale de `apps/reports/aggregates.py` |
| Comparativo ventas / compras / cobranzas / pagos por mes | Adaptar | `apps/reports` ya agrega ventas; faltan compras y pagos (módulo 04) |
| Costo de mercadería (PPP) | **Falta, bloqueante** | No hay costo en `apps/catalog` ni en `apps/inventory/models.py: StockMovement`. Agregar `unit_cost` al movimiento y `avg_cost` por variante, calculado en `apps.inventory.services` (principio ERP 3: stock solo por movimientos). Las compras (`StockMovement.Kind.PURCHASE`, hoy "futuro") traen el costo |
| Facturas, NC y ND como fuente de eventos | Adaptar | `apps/sales/models.py: SalesDocument` ya tiene `doc_type` invoice / credit_note / debit_note "futuro", `tax_total`, `fiscal`. Hoy no separa neto por alícuota a nivel documento: se calcula de `SalesLine.vat_rate` |
| Liquidación de ML (comisión y envío) | Adaptar | `SalesLine.channel_fee` y `Shipment.seller_cost` ya existen (M7); falta el evento `marketplace_settlement` y la conciliación con la factura mensual de ML |
| Saldo a favor de mayoristas | Adaptar | `apps/wholesale/models.py: CustomerBalance` es un libro de altas y usos: cada fila publica `customer_advance` o `advance_applied` |
| Pagos de pedidos | Adaptar | `apps/sales/models.py: Payment` (medio, monto, estado, fecha): cuando pasa a `confirmed` publica `customer_receipt` hacia la cuenta del medio (Mercado Pago, transferencia, efectivo) |
| Moneda | Adaptar | `CURRENCY_CHOICES` (ARS, USD) ya está en `SalesDocument.currency` y `PriceList.currency`. Falta `ExchangeRate` (fecha, moneda, valor, origen manual/automático) y el campo `exchange_rate` en los documentos |
| TC automático diario | Nuevo (opcional) | Tarea periódica de Procrastinate a las 07:00 contra una fuente oficial (BCRA). Solo si Deutsch empieza a usar USD |
| Auditoría | Ya existe | `apps/audit`: registrar alta de asientos manuales, cambios de reglas, cierres y reprocesos |
| Principio "Contabilium es un adaptador" | Aplica | Mientras Contabilium siga facturando, `apps.core.sources` define que la factura viene de allá; el evento contable igual se publica al importar o registrar la factura (`invoiced_in_contabilium`), para tener el libro completo el día que se apague Contabilium |

Recomendación de arquitectura: una app nueva `apps/accounting` que **no importa** modelos de otros módulos; los demás le pasan un `AccountingEvent`. Así se cumple el principio 1 del ADR (los módulos de negocio no conocen detalles ajenos) y la contabilidad se puede apagar sin tocar ventas.

## 10. Fuera de alcance y descartes

| Lo que hace Contabilium | Decisión | Motivo |
|---|---|---|
| PEPS y UEPS como método de valuación | Descartar; solo PPP | UEPS no es aceptado por la norma contable argentina ni por Ganancias [inferido, validar con el contador]; PEPS exige guardar capas de costo. PPP alcanza para una pyme de indumentaria |
| Importar un plan de cuentas que borra el anterior | Descartar | Peligroso; con el plan modelo y altas manuales alcanza. Si hace falta, importación que **agrega** y falla si el código existe |
| "Modificar cuentas masivamente" que pisa todas las líneas con una sola cuenta | Reemplazar | Nuestro reproceso hace contraasiento + asiento nuevo con las reglas actuales; no se pierde la línea original |
| Balance "custom" y "oficial" con exclusiones por cuenta | Descartar | Una sola vista por rubro de exposición. Menos configuración que puede romper asientos |
| Ajuste por inflación automático con índices de FACPCE | Postergar | Es complejo y lo suele hacer el estudio contable sobre el balance. Se carga como asiento manual. Revisar si el contador lo pide (P11) |
| Empresas adicionales (varias razones sociales) | Descartar | Deutsch es una sola sociedad |
| Libro diario copiativo con formato de rúbrica | Postergar | Depende de si el contador rubrica desde el sistema o desde el suyo (P2) |
| Cambio masivo de moneda de todos los productos | Descartar | Irreversible y borra historial de precios; contradice el principio 6 del ADR (precios con historial) |
| Moneda secundaria completa (facturar en USD, cajas en USD) | Postergar | Deutsch no usa USD hoy. Dejar el modelo preparado (`currency` + `exchange_rate`) y diferencia de cambio solo en compras al exterior si aparecen |
| Asientos que se generan en una segunda llamada después de guardar | No copiar | En Contabilium la factura puede quedar sin asiento si falla la segunda llamada. Nosotros publicamos el evento en la misma transacción |
| Centros de costo apagados para ventas por defecto | No copiar | Nosotros los asignamos solos por canal |

## 11. Preguntas abiertas

**Todas las preguntas marcadas con (C) las tiene que validar el contador de Deutsch.** Cada una trae una recomendación para no frenar el diseño.

| # | Pregunta | Para | Recomendación |
|---|---|---|---|
| P1 | ¿Qué norma de exposición aplica a Deutsch hoy (RT 54 en su texto vigente en Córdoba, o todavía RT 8/9)? ¿Qué rubros quiere ver en el balance? | (C) | Diseñar por "rubro de exposición" configurable; los rubros de 5.8 son comunes a ambas |
| P2 | ¿El contador lleva los libros en su propio sistema? Si es así, ¿qué necesita de nosotros: libro diario exportado, subdiarios de IVA, o los asientos en un formato de importación concreto? | (C) | Primer entregable: exportar diario y mayor a Excel y no reemplazar su sistema. Es lo que más valor da con menos riesgo |
| P3 | Si una operación no puede generar su asiento (falta configurar una cuenta), ¿se frena la operación o se guarda y queda pendiente? | Deutsch + (C) | Guardar y dejar pendiente con alerta (como Contabilium). Frenar una venta por contabilidad es peor |
| P4 | ¿Aprueba el plan de cuentas modelo de 5.9? ¿Ventas en una cuenta por canal o una sola cuenta con centro de costo? | (C) | Una cuenta por canal (Local, Online, Mayorista) |
| P5 | ¿Cómo registra hoy las ventas de Mercado Libre: por el bruto con comisión como gasto (como en el Ej. 3) o por el neto? ¿Usa una cuenta puente hasta la factura mensual de ML? | (C) | Bruto + gasto + puente, como el Ej. 3. Es lo que exige la factura al comprador por el total |
| P6 | Devolución con mercadería dañada: ¿vuelve al stock y se da de baja, o va directo a pérdida? | (C) | Directo a "Mercadería dañada" en el mismo asiento de la NC |
| P7 | ¿Qué costo usa hoy para valuar el inventario (último precio de compra, promedio, lista)? ¿Hay costos cargados en Contabilium que podamos importar? | (C) + Deutsch | PPP desde una carga inicial con el último costo de compra conocido |
| P8 | ¿Deutsch es agente de percepción o de retención de IIBB (Córdoba u otra provincia) o de Ganancias? | (C) | Modelar percepciones y retenciones emitidas por jurisdicción, apagadas hasta confirmar |
| P9 | ¿Quiere el asiento mensual de liquidación de IVA en el sistema o lo hace él? | (C) | Que lo haga él (manual o modelo); no automatizar en la primera versión |
| P10 | Si hay importaciones o compras con flete, ¿esos gastos suman al costo de la mercadería? | (C) | Sí, prorrateados por valor en la compra; recién cuando exista el módulo de compras |
| P11 | ¿Necesita ajuste por inflación contable en el sistema? | (C) | No en la primera versión; asiento manual con su hoja de trabajo |
| P12 | Fecha de inicio del libro: ¿desde cuándo cargamos saldos iniciales (por ejemplo, 1 de enero de 2027) y con qué balance de apertura? | (C) + Deutsch | Comenzar al inicio de un ejercicio, con un asiento de apertura manual tomado del último balance |
| P13 | Fecha de cierre del ejercicio de la sociedad | (C) | Cargarla en la configuración apenas se sepa |
| P14 | ¿Los centros de costo actuales (General, Local, Online, Mayorista) siguen sirviendo? ¿Quieren separar Online en ML y Tiendanube? | Deutsch | Mantener los cuatro y agregar ítems ML y Tiendanube debajo de Online |
| P15 | ¿Hay compras o ventas en dólares (importación de mercadería, proveedores del exterior)? | Deutsch | Si no hay, dejar la multimoneda fuera hasta que aparezca |
| P16 | ¿Quién puede cerrar períodos y cargar asientos manuales? | Deutsch | Solo el contador y un dueño (permisos de la sección 7) |

## 12. Tickets propuestos

Pocos y grandes. Orden sugerido: CONT-1 y CONT-2 pueden arrancar ya; CONT-3 depende del costo de mercadería; CONT-4 y CONT-5 al final.

### CONT-1 · Núcleo contable: plan de cuentas, asientos y motor de eventos (XL)

**Alcance.** App `apps/accounting` con `Account`, `AccountRole`, `PostingRule`, `JournalEntry`, `JournalLine`, `PendingAccountingEvent`, `CostCenter` (lo usa CONT-2). Servicio `post_event / reverse_event / reprocess` con el contrato de 5.2. Plan modelo de 5.9 y reglas de la tabla 5.4 cargados por migración de datos. Flag `ACCOUNTING_ENABLED`. Asientos manuales y modelo. Permisos y auditoría de la sección 7.

**Criterios de aceptación.**
1. Un test por cada fila de la tabla 5.4 con los números de los Ej. 1 a 19 genera exactamente las líneas del ejemplo (cuenta, debe, haber, centro).
2. Publicar dos veces el mismo `source_key` deja un solo asiento.
3. `reverse_event` genera un contraasiento cuyas líneas son el espejo del original y deja el original en estado `reversed`; no se puede editar un asiento automático (error al intentar `save` con cambios).
4. Un evento cuyo rol no tiene cuenta configurada no rompe la transacción de la operación: queda un `PendingAccountingEvent` con el error y aparece en una pantalla de pendientes; al configurar la cuenta y reprocesar, se genera el asiento.
5. Ningún asiento queda guardado con debe ≠ haber (test con un evento desbalanceado: queda pendiente, no se guarda).
6. No se puede imputar a una cuenta con hijos ni a una cuenta que no admite manual desde un asiento manual.
7. Con `ACCOUNTING_ENABLED = False`, `post_event` no escribe nada y no falla.
8. `apps/accounting` no importa modelos de `sales`, `inventory`, `wholesale` ni `integrations` (test de imports).

**Dependencias.** Ninguna. **Tamaño:** XL.

### CONT-2 · Centros de costo y fecha de restricción de carga (M)

**Alcance.** ABM de centros (2 niveles, ordenar, renombrar, no borrar con movimientos) con los cuatro de Contabilium precargados. Mapa canal → centro. Configuración con fecha de restricción de carga y fecha de cierre del ejercicio, y `assert_open(fecha)` llamado desde ventas, devoluciones, saldo a favor e inventario. Reportes "Egresos por CC", "Egresos mensuales por CC" e "Ingresos vs Egresos por CC" con exportación a Excel (sobre el libro si está activo; mientras tanto, ingresos por canal desde ventas).

**Criterios de aceptación.**
1. Existen General, Local, Online y Mayorista con un ítem cada uno, como en Contabilium.
2. Un pedido de Mercado Libre queda con centro Online sin intervención; se puede cambiar a mano y queda auditado.
3. Borrar un centro con ítems o con movimientos devuelve error con el mismo sentido que Contabilium.
4. Con fecha de restricción 30/11, crear, editar o anular un pedido, devolución, ajuste de stock o movimiento de saldo a favor con fecha 29/11 falla con mensaje claro; con fecha 1/12, funciona.
5. "Ingresos vs Egresos por CC" de un mes de prueba coincide con la suma manual de las líneas (test con datos del ejemplo de 5.6).

**Dependencias.** CONT-1 (modelo `CostCenter`). **Tamaño:** M.

### CONT-3 · Costo de mercadería (PPP) y asientos de venta, devolución y stock (L)

**Alcance.** `unit_cost` en `StockMovement` y costo promedio por variante mantenido por `apps.inventory.services`. Carga inicial de costos (P7). Publicación de eventos desde facturas, NC, ND, pagos confirmados, liquidaciones de ML (con `channel_fee` y `seller_cost`), saldo a favor y ajustes de stock.

**Criterios de aceptación.**
1. Con 10 u a 20.000 y una entrada de 10 u a 25.000, el PPP queda en 22.500 y una venta de 2 u publica `cogs` = 45.000 (Ej. 1 y 5.5).
2. Una devolución apta reingresa al PPP del momento de la venta y genera el asiento del Ej. 4.
3. Un pedido de ML con comisión y costo de envío cargados genera los asientos 3a y 3b; cuando falta la comisión (`net_pending`), el asiento de liquidación queda pendiente.
4. El balance de sumas y saldos de un mes de prueba cierra (total debe = total haber) y la cuenta Mercaderías coincide con stock × PPP al cierre.
5. Los pedidos históricos (`is_historical`) no generan asientos.

**Dependencias.** CONT-1; módulo 06 (inventario) para la entrada de compras con costo; módulo 01 para facturas. **Tamaño:** L.

### CONT-4 · Libros y estados contables con exportación para el contador (L)

**Alcance.** Libro diario, libro mayor (con saldo acumulado y filtro por cuenta y centro), balance de sumas y saldos, balance general y estado de resultados por rubro de exposición con columna comparativa; exportación a Excel y al formato que pida el contador (P2). Asiento de cierre y de apertura. "Ver asiento" desde cada documento que lo generó.

**Criterios de aceptación.**
1. Con los datos de los ejemplos 1 a 19 cargados, el balance general cumple Activo = Pasivo + PN y el estado de resultados da el mismo resultado que el saldo de "Resultado del ejercicio" después del cierre.
2. El asiento de cierre deja en cero todas las cuentas de resultado y la apertura del día siguiente reproduce los saldos patrimoniales.
3. El Excel del diario trae número, fecha, leyenda, cuenta (código y nombre), debe, haber y centro, y el contador confirma que lo puede importar o usar (validación con él).
4. Desde una factura, nota o pago se llega a su asiento en un click.

**Dependencias.** CONT-1, CONT-3 (para que el resultado tenga costo). **Tamaño:** L.

### CONT-5 · Tipo de cambio y diferencia de cambio (M, condicionado a P15)

**Alcance.** `ExchangeRate` con historial diario, carga manual y tarea opcional de actualización automática a las 07:00; `exchange_rate` en documentos; conversión a ARS en el motor; evento `fx_difference` al cancelar comprobantes en USD (total y parcial).

**Criterios de aceptación.**
1. Una compra de USD 1.000 con TC 1.000 y su pago con TC 1.050 generan el asiento del Ej. 17.
2. Un pago parcial de USD 400 con TC 1.050 genera diferencia de 20.000 y deja USD 600 pendientes a TC 1.000.
3. Ningún asiento se guarda en otra moneda que ARS; las líneas guardan el importe original y el TC.
4. Cambiar el TC global no modifica asientos ya registrados.

**Dependencias.** CONT-1; módulo 04 (compras y pagos). **Tamaño:** M.
