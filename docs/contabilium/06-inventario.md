# 06 · Inventario

Relevado el 2026-12-09 sobre la cuenta real de Deutsch (Plan Pro), solo con GET: HTML de las pantallas, scripts propios de cada una (`/js/views/inventarios/*.js`, `/js/views/reportes/*.js`, `conceptos.js`, `importar.js`, `servicioRemitos.js`), los modelos CSV públicos de importación y la ayuda pública (`ayuda.contabilium.com`, leída por su API de Zendesk). No se apretó ningún botón ni se llamó ningún método de servidor. No se vieron datos reales de stock (los listados se cargan por POST), así que lo que depende de resultados queda **[inferido]** con su pregunta.

## 1. Resumen

- Contabilium guarda el stock **por producto y depósito**. Cada saldo tiene tres números: total (físico), reservado y disponible (total − reservado). Los reportes muestran además un **stock futuro**, que suma las órdenes de compra aceptadas.
- El stock cambia por cinco vías: ventas (factura o cotización), compras "con stock", modificación manual, transferencias entre depósitos y actualización masiva por CSV. Cada cambio queda en "Entradas y salidas" con la cantidad y el saldo resultante.
- Las **órdenes de venta** (manuales o que entran de Tiendanube y Mercado Libre) **reservan**. Al facturarlas, la reserva se convierte en descuento. Presupuestos y remitos no tocan stock.
- Cada integración se ata a un depósito: desde ahí sincroniza stock hacia el canal y ahí reserva las ventas que entran.
- Para Deutsch es la pieza que decide si el sistema propio puede ser **dueño del stock** y publicarlo a Tiendanube y Mercado Libre, en lugar de copiarlo.

## 2. Pantallas

### 2.1 Depósitos (`/modulos/inventarios/inventarios.aspx`)

| Aspecto | Detalle |
|---|---|
| Para qué | Alta, edición, baja e inactivación de depósitos. Ver qué integraciones usan cada uno [pantalla] |
| Filtros | Nombre del depósito; Estado (Activos / Inactivos) [pantalla] |
| Columnas | Nombre (punto verde activo, magenta inactivo), Por defecto reservas, Dirección, Teléfono, Fecha último inventario [pantalla] |
| Acciones por fila | Ver integraciones donde se usa (modal: Integración, Cuenta, Tipo de depósito), Editar, Eliminar [pantalla] |
| Botones | Nuevo depósito, Exportar (descarga un archivo generado en el servidor) [pantalla] |
| Avisos | Al inactivar un depósito con integraciones: "se eliminará de las integraciones asociadas … y producirá cambios en el stock". Al activarlo: puede producir cambios en el stock de esas integraciones [script] |
| Restricciones | No se puede inactivar el depósito "por defecto reservas". Solo se eliminan depósitos no asociados a ventas. El depósito "Principal" se crea solo. Multidepósito desde el plan Pro [ayuda: [Excedentes · Depósitos](https://ayuda.contabilium.com/hc/es/articles/38674707561875), [¿Cómo agrego un depósito?](https://ayuda.contabilium.com/hc/es/articles/360012926014)] |

Nota: `inventarios.js` trae una función `TransferirStock` que manda una lista de precios a `movimientosDeStock.aspx/TransferirStock` y redirige a `listaPrecios.aspx`. Es código copiado de otra pantalla y no se usa desde Depósitos [script]. La transferencia real está en 2.4.

### 2.2 Alta o edición de depósito (`/modulos/inventarios/inventariose.aspx`)

Campos: Nombre*, Activo* (SI/NO), Fecha último inventario físico*, Por defecto reservas (sí/no), Provincia*, Ciudad/Localidad*, Dirección*, Teléfono [pantalla]. Hay campos ocultos con el estado original y si el depósito tiene integraciones (`hdnEstadoOriginal`, `hdnTieneIntegraciones`), que el script usa para mostrar el aviso de 2.1 antes de guardar [script].

### 2.3 Modificación de stock (`/modulos/inventarios/modificacionStock.aspx`)

| Aspecto | Detalle |
|---|---|
| Para qué | Ajuste manual de uno o varios productos en **un** depósito, en un solo lote [pantalla] |
| Cabecera | Depósito* ("Seleccione el depósito en el cual desea modificar el stock"), Nro Referencia (texto libre) [pantalla] |
| Carga de ítems | Producto (buscador), al elegirlo muestra **Stock actual** y **Stock reservado** del depósito. Opción **Reemplazar** (escribe el stock final) u opción **Modificar** (escribe cuánto sumar o restar). Botón Agregar [pantalla][script] |
| Grilla del lote | #, Código, Producto, Tipo, **Valor ingresado**, **Stock actual**, **Stock nuevo**; cada fila se puede editar o quitar [pantalla] |
| Pie | Observaciones; Contabilidad: "Crear asientos automáticos" y centro de costo (solo con módulo contable, Deutsch no lo tiene) [script][ayuda] |
| Botones | Cancelar, Aceptar (aplica todo el lote) [pantalla] |
| Excluidos | Los combos no aparecen: su stock se calcula de sus componentes [ayuda: [¿Cómo hago una modificación de stock?](https://ayuda.contabilium.com/hc/es/articles/360013047753)] |

**Respuesta a "¿el valor ingresado es delta o absoluto?":** depende de la opción [script]:

- **Reemplazar** (tipo `N`): el valor ingresado **es** el stock nuevo (absoluto).
- **Modificar** (tipo `M`): el valor ingresado es un **delta** y el script calcula stock nuevo = stock actual + valor ingresado. Acepta negativos (hay un resto comentado que fijaba el mínimo en −(actual − reservado)).

En los dos casos el servidor recibe el stock nuevo ya calculado, el tipo y el valor ingresado tal cual. Validación: el stock nuevo debe ser ≥ al reservado **en ese depósito** ("El nuevo stock debe ser mayor o igual al reservado en el depósito seleccionado") [script]. Cambiar de depósito con ítems cargados borra el lote ("Al cambiar de inventario se eliminarán las transferencias no realizadas") [script].

### 2.4 Movimientos entre depósitos

**Listado** (`movimientosDeStock.aspx`) [pantalla][script]

| Filtros | Depósito origen, Destino, Nombre/Código de producto, Período (últimos 60/30/15/7 días, ayer, hoy, otro con fecha desde y hasta) |
|---|---|
| Columnas | Fecha, Origen, Destino, Producto ("código - nombre"), Cantidad, Observaciones, Modificado por |
| Botones | Nuevo movimiento, **Movimiento de stock masivo** (lleva al importador de movimientos), Exportar |

Una fila por producto transferido: la transferencia no se lista como documento con número.

**Alta** (`movimientosDeStocke.aspx`) [pantalla][script]

- Depósito Origen*, Depósito Destino*; Producto, muestra Stock Actual del origen; Cantidad a Transferir; Agregar. Grilla: #, Código, Producto, Stock Actual, Cantidad a Transferir. Observaciones. Aceptar.
- Validaciones: origen y destino obligatorios; "La cantidad debe ser mayor a 0"; "La cantidad a transferir no puede superar al stock disponible" (disponible del origen, no total).
- Al aceptar aparece "Transferencia generada correctamente" con el botón **Generar remito**, que llama a `/api/remitos/GenerarRemitoDesdeTransferencia?idTransferencia=…` y descarga el PDF [script].
- Para generar ese remito la empresa tiene que estar cargada como cliente/proveedor con su propio CUIT [ayuda: [¿Cómo cargo movimientos entre depósitos?](https://ayuda.contabilium.com/hc/es/articles/360013047613)]. El remito es un comprobante interno sin CAI y **no mueve stock**: el stock ya lo movió la transferencia [ayuda: [¿Cómo generar un remito?](https://ayuda.contabilium.com/hc/es/articles/4405631799187)].

### 2.5 Actualización masiva de stock (`/importar.aspx?tipo=Stock`)

- Importador genérico: tipo, archivo CSV, Descargar modelo, Descargar ejemplo, vista previa ("Resultados previos a la importación", con filtros Ver todos / errores / OK) y botón final [pantalla].
- Modelo `Stock.csv`: `Codigo;Stock;Inventario` (SKU; cantidad; nombre del depósito) [pantalla: modelo público]. La vista previa muestra Resultado, Código, Stock, Depósito [script].
- **Reemplaza**: "no suma ni descuenta unidades … reemplazarán el stock existente". Si una fila da Error, no se importa nada [ayuda: [¿Cómo actualizo stock de forma masiva?](https://ayuda.contabilium.com/hc/es/articles/360013048133)].
- En el mismo importador está **Movimientos de stock** (transferencias masivas): modelo `MovimientosStock.csv` con `Deposito Origen;Deposito Destino;SKU;Cantidad` [pantalla][script].
- En "Entradas y salidas" la acción queda como "Actualizacion masiva" [pantalla].

### 2.6 Reporte Stock (`/modulos/reportes/stock.aspx`)

| Filtros | Depósito, Tipo (Todos / Productos y variantes / Combos), Estado, Rubro, Sub rubro, Nombre o código de producto o variante, **Agrupar por producto** |
|---|---|
| Columnas | Depósito, Producto (con tipo y código), Stock Tot., Stock Res., Stock Disp., Stock Fut., Costo Interno s/IVA, Precio (precio final y, debajo, "precio unitario + IVA x %"), Valor Total, Costo Total. Montos con moneda |
| Agrupado | Misma tabla sin la columna Depósito (suma todos los depósitos) |
| Exportar | Sí |

Fuente: [pantalla][script]; descripción en [ayuda: [Reportes de productos](https://ayuda.contabilium.com/hc/es/articles/360061803714)].

### 2.7 Reporte Stock mínimo (`/modulos/reportes/stockMinimo.aspx`)

Filtros: Tipo, Estado, Rubro, Sub rubro. Columnas: Depósito, Producto, Rubro, Sub rubro, Stock, Stock disponible (resaltado cuando disponible ≤ mínimo), Stock mínimo. Exportar [pantalla][script].

### 2.8 Entradas y salidas (`/modulos/reportes/historicoStock.aspx`)

| Filtros | Depósito, Movimiento (Actualización masiva, Cambio de depósito, Compra, Migración, Modificación manual, Venta), Producto/Variante, Fecha desde y hasta (valida desde ≤ hasta), Nro Ref / Obs |
|---|---|
| Columnas | Fecha, Depósito, Acción (si es comprobante de venta o compra, muestra el número con enlace al comprobante), Código, Producto, **Cant. modificada**, **Stock actualizado**, Observaciones, **Modificado por** |
| Exportar | Sí |

Fuente: [pantalla][script]. No hay acción propia de "Devolución" ni de "Nota de crédito": entran como comprobante (Venta o Compra) **[inferido]**, a confirmar viendo una NC en el reporte.

### 2.9 Detalle de reservas (`/modulos/reportes/reservasDetalle.aspx`)

- Filtros: Código o nombre de producto o variante, Fecha desde y hasta [pantalla].
- Columnas: Depósito, Cliente, Fecha, Origen (manual o integración), Estado de la orden, Nro Orden, Producto (con presentación si tiene), Cantidad [pantalla].
- Estados que pinta: Pendiente, Pagada, Parcialmente Pagada, Abierta, Aceptada, Archivada, Cerrada, Finalizada, Cancelada (con motivo si se anuló a mano), Devuelto, "A revisar" [script].
- **Cancelar reservas masivamente**: Fecha desde*, Fecha hasta*, Integración* y motivo obligatorio. Avisa que es "IRREVERSIBLE" y que "aumentará el stock" (disponible) [script].

### 2.10 Kardex y stock en la ficha del producto

- En el listado de productos, el modal de historial tiene "Exportar" que llama `conceptos.aspx/exportarKardex` con el id del producto y devuelve un archivo [script]. No se vio el contenido **[inferido: los mismos movimientos de 2.8 para un producto, con saldo]**.
- El listado de productos abre un modal de stock por depósito (`getStock`): Depósito y Cantidad; para combos: Ítems del combo, Cant., Stock producto, Disponible, Stock combo (*) [script].
- Al dar de alta un producto se puede cargar stock inicial por depósito (`ModificarStockEnDepositos`). Ese movimiento no genera asiento ni aparece en Entradas y salidas [script][ayuda: [¿Cómo cargo Productos o Servicios?](https://ayuda.contabilium.com/hc/es/articles/27645080410387)].
- El menú tiene además "Stock por despacho de importación" (`liReportesStockPorDespachoImportacion`), que no se relevó [pantalla].

## 3. Entidades y campos

### Depósito (`Inventario`)

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| Nombre | texto | sí | | Clave para el CSV de stock (columna `Inventario`) [script] |
| Activo | sí/no | sí | SI, NO | No se inactiva si es "por defecto reservas"; inactivar lo saca de las integraciones [ayuda][script] |
| Por defecto reservas | sí/no | no | | Depósito donde caen las reservas sin depósito vinculado y donde se cuenta el stock futuro [ayuda] **[inferido: uno solo por cuenta]** |
| Fecha último inventario físico | fecha | sí | | Informativa; no se vio que dispare nada [pantalla] |
| Provincia, Ciudad, Dirección | listas y texto | sí | | Datos de contacto [pantalla] |
| Teléfono | texto | no | | [pantalla] |

### Saldo por producto y depósito

| Campo | Tipo | Regla |
|---|---|---|
| Stock (total) | decimal, hasta 4 decimales según preferencia de la cuenta | Físico registrado [script][ayuda: [decimales](https://ayuda.contabilium.com/hc/es/articles/360016888974)] |
| Stock reservado | decimal | Suma de órdenes de venta pendientes y borradores de factura en ese depósito [ayuda] |
| Stock disponible | decimal | Total − reservado [pantalla] |
| Stock futuro | decimal | Considera órdenes de compra "Aceptadas" en el depósito por defecto reservas [ayuda]. Fórmula exacta en §5 **[inferido]** |
| Stock mínimo | decimal | **Uno por producto** (campo de la ficha), comparado contra el disponible de cada depósito [script] **[inferido]** |

### Modificación de stock (lote)

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| Depósito | id | sí | Uno por lote [script] |
| Nro referencia | texto | no | Se busca después desde "Nro Ref / Obs" en Entradas y salidas [pantalla] |
| Observaciones | texto | no | [pantalla] |
| Ítem: producto | id | sí | No combos [ayuda] |
| Ítem: tipo | `N` reemplazar / `M` modificar | sí | [script] |
| Ítem: valor ingresado | decimal | sí | N: absoluto; M: delta [script] |
| Ítem: stock nuevo | decimal | calculado | ≥ reservado del depósito [script] |

### Transferencia entre depósitos

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| Origen, Destino | id de depósito | sí | **[inferido]** distintos entre sí; el script no lo valida |
| Ítem: producto, cantidad | id, decimal | sí | 0 < cantidad ≤ disponible en origen [script] |
| Observaciones | texto | no | [pantalla] |
| Remito | documento | no | Se genera a pedido después de aceptar [script] |
| Usuario, fecha | auditoría | auto | "Modificado por" en el listado [pantalla] |

### Movimiento (historial, "Entradas y salidas")

| Campo | Valores | Fuente |
|---|---|---|
| Fecha, Depósito, Producto | | [pantalla] |
| Acción | Actualización masiva, Cambio de depósito, Compra, Migración, Modificación manual, Venta | [pantalla] |
| Comprobante | Factura de venta o de compra, con enlace | [script] |
| Cant. modificada | Con signo **[inferido]** | [pantalla] |
| Stock actualizado | Saldo después del movimiento | [pantalla] |
| Observaciones, Modificado por | | [pantalla] |

### Reserva

| Campo | Fuente |
|---|---|
| Depósito, Cliente, Fecha, Origen (integración o manual), Estado de la orden, Nro de orden, Producto, Cantidad (y presentación) | [pantalla] |

## 4. Flujos y estados

### Qué documento mueve qué

```mermaid
flowchart LR
    P[Presupuesto] -->|no toca stock| OV
    I[Venta de Tiendanube o ML] -->|entra como| OV[Orden de venta pendiente]
    OV -->|reserva +| R[(Reservado)]
    OV -->|facturar o cotización| F[Factura / Cotización]
    F -->|libera reserva -, descuenta total -| T[(Total)]
    B[Factura en borrador] -->|reserva +| R
    OC[Orden de compra aceptada] -->|suma| FUT[(Stock futuro)]
    C[Compra con stock] -->|suma total +| T
    NCC[NC de compra con stock] -->|resta total -| T
    NC[NC de venta / devolución] -->|repone total +| T
    RM[Remito] -.->|no toca stock| T
    MS[Modificación manual] -->|reemplaza o suma| T
    TR[Transferencia] -->|resta en origen, suma en destino| T
    CSV[Actualización masiva] -->|reemplaza| T
```

Fuentes: OV reserva mientras está Pendiente [ayuda: [orden de venta](https://ayuda.contabilium.com/hc/es/articles/360016430234)]; al asociarse a factura o cotización la reserva se libera y se descuenta; presupuesto no toca stock; cotización descuenta igual que factura [ayuda: [diferencias entre comprobantes](https://ayuda.contabilium.com/hc/es/articles/360015559114)]; borrador reserva [ayuda: [facturar ventas online](https://ayuda.contabilium.com/hc/es/articles/360014645833)]; OC aceptada a stock futuro, Pendiente/Pagado/Conciliado no tocan [ayuda: [orden de compra](https://ayuda.contabilium.com/hc/es/articles/360016554473)]; compra c/stock y su NC [ayuda: [cargar compra](https://ayuda.contabilium.com/hc/es/articles/360013045653), [NC de compra](https://ayuda.contabilium.com/hc/es/articles/49286456533139)]; remito no mueve [ayuda]; NC de venta repone: el POS dice que la devolución "actualiza el stock" [ayuda: [Punto de venta](https://ayuda.contabilium.com/hc/es/articles/360061319994)], el resto **[inferido]**.

### Reserva de una orden de venta

```mermaid
stateDiagram-v2
    [*] --> Reservada: OV pendiente (manual o integración)
    Reservada --> Consumida: se factura o se hace cotización
    Reservada --> Liberada: OV cancelada
    Reservada --> Liberada: cancelación masiva de reservas (por integración y fechas)
    Consumida --> [*]
    Liberada --> [*]
```

El depósito de la reserva es el vinculado a la integración (en ML multiorigen, el de la ubicación de la venta) y, si no hay, el "por defecto reservas". Al facturar se descuenta del depósito de la orden, que es editable al emitir; se permite descontar de un depósito inactivo [ayuda: [Stock Multi Origen](https://ayuda.contabilium.com/hc/es/articles/43201815526547)].

### Transferencia

```mermaid
sequenceDiagram
    actor U as Usuario
    participant S as Contabilium
    U->>S: origen, destino, ítems (agregarItem ×n, lote en sesión)
    U->>S: Aceptar (TransferirStock)
    S->>S: por ítem: origen −cant, destino +cant, historial "Cambio de depósito"
    S-->>U: id de transferencia
    U->>S: Generar remito (opcional)
    S-->>U: PDF del remito interno, sin mover stock
```

### Devoluciones de integraciones

Por defecto una devolución de ML repone stock sola. Si la integración tiene "Deshabilitar reposición de stock en devoluciones", la venta queda "A revisar" y no repone [ayuda: [Integración con Tiendanube](https://ayuda.contabilium.com/hc/es/articles/360015660814)].

## 5. Reglas de negocio y cálculos

| # | Regla | Fórmula | Ejemplo (inventado) | Origen |
|---|---|---|---|---|
| R1 | Disponible | disp = total − reservado | total 20, reservado 3 → disp 17 | [pantalla] |
| R2 | Modificar (delta) | nuevo = actual + valor | actual 20, valor −4 → nuevo 16 | [script] |
| R3 | Reemplazar (absoluto) | nuevo = valor | actual 20, valor 12 → nuevo 12; cant. modificada −8 | [script] |
| R4 | Piso del ajuste | nuevo ≥ reservado del depósito | reservado 3: reemplazar por 2 → error | [script] |
| R5 | Transferencia | 0 < cant ≤ disp(origen); origen −cant, destino +cant | Local disp 17, pasar 5 a Showroom → Local 15 total, Showroom +5 | [script] |
| R6 | Actualización masiva | total = valor del CSV; todo o nada | `ANT-01;30;Local` deja 30 en Local | [ayuda] |
| R7 | Venta desde OV | reservado −q, total −q (disp no cambia) | OV de 2: antes 20/3/17, después 18/1/17 | [ayuda] |
| R8 | Factura directa (sin OV) | total −q | 18 → 16 | [ayuda] |
| R9 | Stock futuro | **[inferido]** fut = disp + Σ OC aceptadas pendientes de recibir | disp 17, OC aceptada de 10 → fut 27 | [ayuda] parcial. Pregunta: ¿fut suma al disponible o al total, y la OC se descuenta al cargar la compra? |
| R10 | Valor total | **[inferido]** stock tot × precio final | 20 × $15.000 = $300.000 | [pantalla] |
| R11 | Costo total | **[inferido]** stock tot × costo interno s/IVA | 20 × $7.000 = $140.000 | [pantalla] |
| R12 | Alerta de stock mínimo | disp(depósito) ≤ mínimo → resalta y manda mail | mínimo 5, disp 4 → alerta | [script][ayuda: [alertas](https://ayuda.contabilium.com/hc/es/articles/1500011217082)] |
| R13 | Stock de combo | **[inferido]** min sobre componentes de ⌊disp(componente) / cant en combo⌋, en un mismo depósito | gorra disp 9 (×1), antiparra disp 4 (×2) → combo 2 | [ayuda]: componentes en el mismo depósito; si uno queda en 0 se pausan las publicaciones |
| R14 | Integración sin depósito | publica la suma de todos los depósitos | Local 10 + Showroom 5 → canal 15 | [ayuda] |
| R15 | ML Full | no se sincroniza stock hacia el depósito Full | | [ayuda] |
| R16 | Pausa por stock mínimo | regla de sincronización: si el stock publicado ≤ mínimo de la regla, pausa la publicación | mínimo 1 y quedan 1 → pausa | [ayuda: [reglas de sincronización](https://ayuda.contabilium.com/hc/es/articles/50176669864979)] |
| R17 | Decimales | stock hasta 4 decimales o enteros, según preferencia | | [ayuda] |
| R18 | Valuación | PPP por defecto; PEPS u otros solo con módulo contable | | [ayuda: [valuación](https://ayuda.contabilium.com/hc/es/articles/1500003957141)] |
| R19 | Carga inicial | stock inicial del alta de producto no deja historial | | [ayuda] |

## 6. Llamadas al servidor

Todos son POST (no se llamaron). Los de lote (`agregarItem`, `obtenerItems`, `eliminarItem`, `limpiarItems`, `cantidadItems`) guardan el lote en la sesión del servidor hasta el Aceptar [script].

| Método | Qué hace | Qué toca |
|---|---|---|
| `inventarios.aspx/getResults`, `/export` | Lista y exporta depósitos (condición, estado, página) | lectura |
| `inventarios.aspx/getIntegraciones?id=` (GET) | Integraciones que usan el depósito | lectura |
| `inventarios.aspx/delete` | Elimina depósito | depósito |
| `inventariose.aspx/guardar` | Alta o edición: id, nombre, activo, provincia, ciudad, dirección, teléfono, defectoReservas, fechaUltimoInventario | depósito; integraciones si se inactiva |
| `modificacionStock.aspx/obtenerStockConcepto` | Stock actual, reservado total y reservado del depósito de un producto | lectura |
| `modificacionStock.aspx/agregarItem` | Suma ítem al lote: producto, depósito, cantidad (stock nuevo), tipo N/M, valor ingresado | sesión |
| `modificacionStock.aspx/ModificarStock` | Aplica el lote: depósito, nroRef, observaciones, crearAsiento, centro de costo | saldo, historial, asiento opcional |
| `movimientosDeStock.aspx/getResults`, `/export` | Lista transferencias: origen, destino, producto, período, fechas | lectura |
| `movimientosDeStocke.aspx/obtenerStockConcepto`, `agregarItem` | Igual que arriba para transferir (cantidad) | sesión |
| `movimientosDeStocke.aspx/TransferirStock` | Aplica: origen, destino, observaciones; devuelve id | saldos de dos depósitos, historial |
| `/api/remitos/GenerarRemitoDesdeTransferencia?idTransferencia=` | Crea remito interno de la transferencia | remito |
| `importar.aspx/leerArchivoCSVStock`, `RealizarImportacionStock` | Vista previa y aplicación del CSV de stock | saldos, historial |
| `importar.aspx/leerArchivoCSVMovimientoEntreDepositos`, `RealizarMovimientoStockMasivo` | Transferencias masivas por CSV | saldos, historial |
| `conceptos.aspx/getStock` | Stock por depósito o desglose de combo | lectura |
| `conceptos.aspx/ObtenerTablaConInventariosActivos`, `conceptose.aspx/ModificarStockEnDepositos` | Carga de stock inicial por depósito en el alta de producto | saldos (sin historial) |
| `conceptos.aspx/exportarKardex` | Archivo kardex de un producto | lectura |
| `stock.aspx/getResults`, `/export` | Reporte de stock: tipo, estado, depósito, concepto, rubro, sub rubro, agrupar | lectura |
| `stockMinimo.aspx/getResults`, `/export` | Reporte de mínimo | lectura |
| `historicoStock.aspx/getResults`, `/export` | Entradas y salidas: producto, depósito, acción, fechas, ref | lectura |
| `reservasDetalle.aspx/getResults`, `/export`, `ObtenerCuentas` | Reservas; cuentas de integración para el modal | lectura |
| `reservasDetalle.aspx/cancelarReservas` | Cancela reservas de una integración entre fechas, con motivo | reservas, órdenes |

## 7. Permisos

- Cada usuario adicional tiene una lista de **depósitos a los que accede**, igual que puntos de venta y cajas. Al crear un depósito hay que darle acceso a los usuarios [ayuda: [usuarios](https://ayuda.contabilium.com/hc/es/articles/360013090553), [agregar depósito](https://ayuda.contabilium.com/hc/es/articles/360012926014)].
- Las pantallas de Inventarios y los reportes se habilitan por módulo y función en "Permisos personalizados". Cada pantalla carga `permisos.js`, que no se leyó en detalle **[inferido]**: hay un permiso por pantalla (depósitos, modificación, movimientos, actualización masiva, cada reporte). Se cubre en `08-reportes-configuracion.md`.
- El ajuste con asiento contable depende del módulo contable, que Deutsch no tiene.

## 8. Efectos en otros módulos

| Módulo | Efecto |
|---|---|
| Integraciones (TN, ML) | El saldo del depósito vinculado se publica al canal; sin depósito vinculado, la suma de todos. Inactivar un depósito lo saca de la integración y cambia lo publicado. Las ventas que entran reservan en el depósito de la integración |
| Ventas | Factura y cotización descuentan; borrador de factura y orden de venta reservan; NC de venta repone; presupuesto y remito no tocan. El depósito se elige o se hereda de la OV |
| Compras | Compra "con stock" suma en el depósito elegido y su NC resta; despacho de importación suma al cargarse; OC aceptada suma a stock futuro |
| Combos | No se ajustan: su stock sale de los componentes. Si un componente queda en 0, se pausan sus publicaciones |
| Contabilidad | Ajuste manual con asiento opcional; costo de mercadería vendida por PPP o PEPS (solo con módulo contable) |
| Remitos | La transferencia genera remito interno a pedido; el remito no toca stock |
| Alertas | Mail de stock mínimo |

## 9. Comparación con nuestro sistema

### 9.1 Lo que hay hoy

| Pieza | Dónde | Estado |
|---|---|---|
| Depósito con código, nombre y "por defecto" (sembrado `LOCAL`) | `apps/inventory/models.py` (`Warehouse`), `apps/inventory/migrations/0002_seed_warehouse.py` | Existe |
| Saldo por variante y depósito: `on_hand`, `reserved`, `available` | `apps/inventory/models.py` (`StockLevel`) | Existe; equivale a total, reservado y disponible |
| Movimiento con tipo, signo, si afecta físico o reservado, origen, referencia genérica, usuario, nota y saldo después (`on_hand_after`) | `apps/inventory/models.py` (`StockMovement`) | Existe; es el "Entradas y salidas" de Contabilium. Tipos `PURCHASE`, `ADJUSTMENT`, `TRANSFER` declarados sin uso |
| Escritura única de stock | `apps/inventory/services.py`: `apply_sync_level` (iguala a un valor absoluto, como "Reemplazar" o el CSV) y `change_reserved` (reserva y libera) | Existe |
| Reservas de pedidos mayoristas, liberación al facturar, cancelar o ajustar | `apps/wholesale/checkout.py`, `apps/wholesale/payments.py` (`release_reservation`, `reserved_by_document`) | Existe, solo depósito por defecto y solo canal mayorista |
| Alerta "venta sin stock" | `apps/sales/sync.py` (`check_stock`) | Existe, mira depósito por defecto |
| Reporte "se agota seguido" sobre `on_hand_after` y top de productos con stock | `apps/reports/queries.py` (`stockouts`, `top_products`) | Existe |
| Vista stock y precio por canal, diferencias | `apps/catalog/channel_view.py`, `apps/catalog/quality.py` | Existe |
| Stock de Tiendanube copiado al sistema | `apps/integrations/adapters/tiendanube/catalog.py` llama `apply_sync_level` si `STOCK_FEED_CHANNEL == "tiendanube"` (`config/settings/base.py`) | Existe: hoy el stock del sistema es **espejo** |
| Regla de oro (dos llaves: `ALLOW_CHANNEL_WRITES` y `ChannelWriteSwitch`) | `apps/integrations/guard.py` | Existe |
| `write_stock` de los adaptadores | `apps/integrations/adapters/tiendanube/adapter.py`, `apps/integrations/adapters/mercadolibre/adapter.py` | Existe pero bloqueado por la regla de oro |
| Devoluciones: alerta para ajustar en Contabilium, no tocan stock | `specs/centro-pedidos/design.md` §6 | Existe; pasa a mover stock |

### 9.2 Funcionalidad por funcionalidad

| Funcionalidad de Contabilium | Nuestro sistema | Qué hacer |
|---|---|---|
| ABM de depósitos | `Warehouse` mínimo | **Adaptar**: sumar `is_active`, `is_reservation_default` (o reusar `is_default`), dirección, teléfono, fecha de último inventario; regla "no inactivar el de reservas"; no borrar si tiene movimientos |
| Acceso de usuarios por depósito | No hay | **Nuevo**, solo si Deutsch tiene más de un depósito con personas distintas. Si no, descartar (ver §10) |
| Modificación de stock (Reemplazar/Modificar, ref, obs, lote) | `apply_sync_level` hace "Reemplazar" sin documento | **Adaptar**: documento `StockAdjustment` con líneas (modo, valor ingresado, stock antes, stock nuevo), validación R4, un movimiento `ADJUSTMENT` por línea con referencia al documento |
| Transferencia entre depósitos y remito | Tipo `TRANSFER` declarado | **Nuevo**: documento `StockTransfer` con líneas, dos movimientos por línea en una transacción, validación R5, PDF de remito interno con el mismo motor de PDF del sistema |
| Actualización masiva por CSV (absoluta) y movimientos masivos | Importador de Contabilium en `apps/catalog/contabilium_import.py` (no toca `StockLevel`) | **Nuevo** (reusar el patrón vista previa → aplicar): CSV `sku;stock;deposito` que genera un `StockAdjustment` en modo Reemplazar, todo o nada; y CSV de transferencias |
| Reservas por orden de venta e integraciones | Solo mayorista, depósito por defecto | **Adaptar**: que todo pedido (TN, ML no Full, manual, mayorista) reserve en el depósito del canal al entrar y consuma al facturar o despachar |
| Descuento por factura | No hay facturación propia todavía | **Nuevo** junto con `01-facturacion.md`: emitir factura de un pedido consume la reserva (`SALE`) |
| NC, devolución | Alerta manual | **Adaptar**: devolución recibida "apta para reventa" repone (`RETURN`); "dañada" no repone o va a un depósito de dañados |
| Compra con stock, OC y stock futuro | Tipo `PURCHASE` declarado | **Nuevo** con `04-compras-pagos.md`: recepción suma; OC aceptada alimenta "futuro" calculado, sin guardar |
| Combos | No hay combos en catálogo | **Nuevo** si Deutsch vende kits (R13 calculado, nunca guardado) |
| Reporte de stock valorizado | No hay | **Nuevo**: total, reservado, disponible, futuro, costo y precio por depósito o agrupado, Excel |
| Stock mínimo y alerta | No hay mínimo | **Nuevo**: `Variant.min_stock` (o por depósito), reporte y alerta por el motor de alertas existente (`apps/alerts`), no por mail suelto |
| Entradas y salidas / kardex | `StockMovement` con `on_hand_after` | **Adaptar**: pantalla con filtros y Excel; mapear tipos a las acciones de Contabilium |
| Detalle de reservas y cancelación masiva | Movimientos con `affects="reserved"` | **Adaptar**: pantalla de reservas vivas por pedido; liberar por pedido (no masivo por fechas) |
| Integración ↔ depósito, publicar stock a canales | Regla de oro, todo bloqueado | **Nuevo**: ver 9.3 |

### 9.3 Si el sistema pasa a ser el dueño del stock

Hoy el flujo es Tiendanube → sistema (espejo) y Contabilium es dueño del stock real. Pasar a ser dueño invierte el flujo. Implica:

1. **Una sola fuente que escribe.** Mientras Contabilium tenga la sincronización de stock prendida con TN y ML, no se puede encender la nuestra: habría dos escritores. El corte es en un orden fijo: apagar "Sincronizar stock" en las integraciones de Contabilium → tomar foto del stock (export del reporte de Stock por depósito) → cargarla como `StockAdjustment` de apertura → poner `STOCK_FEED_CHANNEL` en un valor nuevo (`system`) para que la importación de TN deje de pisar `StockLevel` → prender las dos llaves de `apps/integrations/guard.py` para stock.
2. **Toda venta descuenta en el sistema.** Hoy las ventas de TN y ML ya bajan su propio stock en el canal y el sistema lo copia. Siendo dueños, el pedido que entra por webhook tiene que reservar en el sistema al instante y consumirse al facturar o despachar. Si un pedido no tiene SKU vinculado, no descuenta: eso ya lo alerta `apps/catalog/quality.py` y pasa a ser bloqueante.
3. **Qué se publica.** Por canal, `disponible` del depósito vinculado (R14 si no hay vínculo), menos un **colchón de seguridad** configurable para cubrir la ventana entre que se vende en un canal y se actualiza el otro. Ejemplo: disponible 3, colchón 1 → se publica 2 en TN y 2 en ML; una venta en TN deja 2 disponibles y se republica 1.
4. **Mecánica de envío.** Cada movimiento que cambia el disponible de una variante encola un "publicar stock" por canal (outbox con antirrebote de unos segundos), que manda el valor **absoluto** con `write_stock`. Reintentos con backoff, y una conciliación diaria que compara canal contra sistema y corrige, guardada en `SyncRun`.
5. **Mercado Libre Full no se publica**: ese stock es de ML. Se muestra aparte, como hoy (`ml_full` en `channel_view.py`). Con multiorigen hay que mapear cada ubicación de ML a un depósito, como hace Contabilium.
6. **Cambios hechos a mano en el panel del canal** pasan a ser errores: la conciliación los pisa y deja una alerta con el valor anterior.
7. **Contabilium deja de saber el stock.** Si sigue emitiendo facturas durante la transición, sus descuentos de stock no importan, pero hay que apagarlos (o dejar sus productos sin depósito) para que no muestre números falsos.

## 10. Fuera de alcance y descartes

| Qué | Por qué no |
|---|---|
| Asiento contable del ajuste y valuación PPP/PEPS | Deutsch no usa el módulo contable de Contabilium; se resuelve en `07-contabilidad.md` si hace falta |
| Lote de ítems guardado en la sesión del servidor | Es un detalle técnico viejo; un formulario con líneas en el navegador alcanza |
| Cancelación masiva de reservas por integración y rango de fechas | Es un parche para reservas que quedaron colgadas por sincronizaciones fallidas. Nuestras reservas cuelgan de un pedido con estado: se liberan al cancelar el pedido |
| Fecha de último inventario como campo suelto | Mejor que salga del último ajuste de inventario físico (documento con fecha) |
| Carga de stock inicial sin historial al dar de alta un producto | Rompe la trazabilidad; todo stock entra con movimiento |
| Restricción de "remito de transferencia exige a la empresa como cliente" | Es una limitación de cómo Contabilium arma remitos; el nuestro sale del depósito y la empresa |
| Precio y valor total con moneda extranjera | Deutsch vende en pesos |
| Reglas de sincronización por tipo de publicación y rango de precio | Para stock alcanza con colchón y pausa por stock 0; los precios están en `02-circuito-comercial.md` |

## 11. Preguntas abiertas

| # | Pregunta | Para | Recomendación |
|---|---|---|---|
| P1 | ¿Cuántos depósitos físicos hay hoy (local, depósito, showroom) y qué depósito tiene vinculado cada integración en Contabilium? | Deutsch | Empezar con uno (`LOCAL`) más ML Full aparte; sumar depósitos solo si hay stock físicamente separado que se cuenta por separado |
| P2 | ¿El stock se descuenta al facturar o al despachar? En Contabilium es al facturar | Deutsch | Reservar al entrar el pedido y consumir **al despachar** (cuando sale físicamente); la factura no mueve stock. Así el stock del sistema coincide con el estante |
| P3 | ¿Qué fórmula usa el Stock Fut. (sobre disponible o total, y si se descuenta al recibir)? | Ver una OC aceptada en el reporte (lectura) | Calcular futuro = disponible + pendiente de recibir de OC confirmadas |
| P4 | ¿Una NC o devolución aparece en Entradas y salidas como "Venta" con cantidad positiva? | Ver una NC real en el reporte (lectura) | No depende de la respuesta: tendremos tipo `RETURN` propio |
| P5 | ¿Deutsch vende combos o kits? | Deutsch | Si no, dejar combos fuera de la primera entrega |
| P6 | ¿Qué colchón de seguridad quieren por canal? | Deutsch | 0 en TN, 1 en ML para productos con menos de 5 unidades; configurable por variante |
| P7 | ¿El stock mínimo es por producto o por producto y depósito? | Deutsch | Por variante (como Contabilium); por depósito solo si P1 da más de un depósito con reposición propia |
| P8 | ¿Usan "Actualización masiva" para el conteo físico anual? | Deutsch | Sí: el CSV genera un ajuste de inventario físico con fecha, que reemplaza la "fecha de último inventario" |
| P9 | ¿Cuándo se apaga la sincronización de stock de Contabilium? | Deutsch y nosotros | En la misma ventana que el corte de 9.3, nunca antes ni después |

## 12. Tickets propuestos

### INV-1 · Depósitos y documentos de stock (L)

**Alcance:** `Warehouse` con activo, depósito de reservas, datos de contacto. Documentos `StockAdjustment` (Reemplazar y Modificar, ref, observaciones, líneas) y `StockTransfer` (origen, destino, líneas, remito interno en PDF). Importadores CSV de ajuste absoluto y de transferencias, con vista previa todo o nada. Todo pasa por `apps/inventory/services.py`.

**Criterios de aceptación:**
- Reemplazar 12 sobre 20 deja `on_hand` 12 y un movimiento `ADJUSTMENT` de −8 con `on_hand_after` 12 y referencia al documento.
- Modificar −4 sobre 20 deja 16.
- Un ajuste que deja `on_hand` < `reserved` del depósito se rechaza con mensaje y no crea nada.
- Una transferencia de 5 con disponible 4 en origen se rechaza; con disponible 17 deja −5 en origen y +5 en destino en la misma transacción, y el remito PDF lista ítems y cantidades.
- Un CSV con una fila con SKU inexistente no aplica ninguna fila.
- No se puede inactivar el depósito de reservas ni borrar un depósito con movimientos.
- Cada acción queda en `AuditLog`.

**Depende de:** nada. **Tamaño:** L.

### INV-2 · Reservas y consumo por pedidos, compras y devoluciones (L)

**Alcance:** Todo pedido no Full reserva al entrar en el depósito del canal y consume al despachar (o al facturar, según P2). Cancelar libera. Devolución apta repone (`RETURN`). Recepción de compra suma (`PURCHASE`). Stock futuro calculado. Generalizar lo de `apps/wholesale/payments.py` a `apps/sales`.

**Criterios de aceptación:**
- Pedido TN de 2 unidades sobre 20/0: queda 20/2/18; al despachar, 18/0/18, con movimientos `RESERVATION`, `RELEASE` y `SALE` referidos al pedido.
- Cancelar el pedido antes de despachar deja 20/0/20.
- Reprocesar el mismo webhook no duplica la reserva.
- Pedido ML Full no toca `StockLevel`.
- Devolución de 1 "apta" suma 1; "dañada" no suma y queda registrada.
- La alerta `returns.received_adjust_stock` deja de emitirse cuando el sistema es dueño del stock.

**Depende de:** INV-1; facturación (`01`) si P2 dice "al facturar"; compras (`04`) para `PURCHASE`. **Tamaño:** L.

### INV-3 · Reportes de inventario y stock mínimo (M)

**Alcance:** Pantallas con Excel: Stock (por depósito o agrupado, total, reservado, disponible, futuro, costo, precio, valor total y costo total), Stock mínimo, Entradas y salidas (filtros depósito, tipo, producto, fechas, ref), Reservas vivas por pedido. `min_stock` en variante y alerta por `apps/alerts`.

**Criterios de aceptación:**
- Con 20 unidades, costo $7.000 y precio $15.000, el reporte muestra valor $300.000 y costo $140.000.
- Agrupado suma los depósitos.
- Con mínimo 5 y disponible 4, la variante aparece resaltada y se emite una sola alerta hasta que vuelve a superar el mínimo.
- Entradas y salidas muestra saldo después de cada movimiento y coincide con `StockLevel` actual en la última fila.
- Los Excel tienen los mismos encabezados que la pantalla.

**Depende de:** INV-1; INV-2 para reservas y futuro. **Tamaño:** M.

### INV-4 · El sistema dueño del stock: corte y publicación a Tiendanube y Mercado Libre (XL)

**Alcance:** Vínculo canal ↔ depósito (y ubicaciones de ML multiorigen), colchón de seguridad, outbox "publicar stock" con antirrebote y reintentos sobre `write_stock`, conciliación diaria, procedimiento de corte de 9.3 como comando con modo ensayo. `STOCK_FEED_CHANNEL="system"` deja de aplicar stock de TN.

**Criterios de aceptación:**
- Con el interruptor apagado no sale ninguna escritura y queda `integration.write_blocked`.
- Con el interruptor prendido, un ajuste de 10 a 7 publica 7 (menos el colchón) en TN y ML no Full en menos de un minuto, en una sola llamada por canal aunque haya habido tres movimientos seguidos.
- Si el canal falla, reintenta y, tras N fallas, alerta.
- La conciliación detecta un valor cambiado a mano en TN, lo corrige y alerta.
- ML Full nunca recibe escrituras.
- El comando de corte en modo ensayo muestra, por variante, stock de Contabilium, stock del sistema y diferencia, sin escribir nada.

**Depende de:** INV-1, INV-2; decisión P9. **Tamaño:** XL.
