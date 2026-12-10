# 01 · Facturación (comprobantes de venta y ARCA)

> Relevado el 2026-12-09 sobre la cuenta real de Deutsch (Plan Pro) con lectura GET de páginas y scripts desde el navegador lateral, más el manual oficial de WSFEv1 de ARCA y la ayuda pública. No se emitió, guardó ni previsualizó nada, y no se llamó a ningún método de servidor. La cuenta no tiene comprobantes, así que el listado se ve en su estado vacío (sin grilla de columnas). La ayuda pública (ayuda.contabilium.com) responde 403 a la lectura automática: lo que figura como [ayuda] sale de los resúmenes del buscador. El material crudo de ARCA (manual y especificación del QR en texto) quedó en `local/contabilium-crudo/arca/`.

**Hallazgo que condiciona todo el documento:** en la cuenta de Deutsch la factura electrónica **no está activada** [pantalla]: el campo oculto que lo indica vale 0, el selector "Modo" solo ofrece "Talonario preimpreso" y el módulo "Facturador automático" muestra el aviso "para utilizarlo, primero necesitás activar la facturación electrónica". Hoy Contabilium no puede emitir CAE para Deutsch sin que soporte lo habilite (ver pregunta 11.1).

Datos de configuración leídos (no personales) [pantalla]: Deutsch es Responsable Inscripto; carga precios con IVA incluido; no es agente de percepción de IVA ni de IIBB; el envío automático por mail está apagado; la Factura M está oculta; aparece la opción "Emitir como consumidor final" (RI a RI); el vencimiento de cobro por defecto es 30 días; la cuenta no tiene multimoneda activada.

## 1. Resumen

1. Emitir comprobantes de venta (Factura, Nota de débito y Nota de crédito clases A, B, C y M; Factura de crédito electrónica MiPyME; exportación) contra ARCA, obteniendo CAE y su vencimiento, con numeración correlativa por punto de venta y tipo.
2. Calcular totales: neto gravado por alícuota, no gravado, exento, IVA, percepciones (IVA, IIBB, RG 5329) y total, en pesos o en moneda extranjera con tipo de cambio.
3. Generar el PDF fiscal (con QR de ARCA), enviarlo por mail, imprimirlo en lote y, si la condición de venta lo pide, cobrarlo solo.
4. Anular con nota de crédito (copia los ítems de la factura), facturar desde una orden de venta, generar remito y asientos contables desde la factura.
5. Configuración en Mi cuenta: puntos de venta ARCA, tipos especiales (FCE, leyendas), formato del PDF, condiciones de venta, observaciones por defecto, envío de comprobantes, actividades, agente de percepción, IIBB.

## 2. Pantallas

### 2.1 Listado de comprobantes — `/comprobantes.aspx`

- Para qué: buscar y operar sobre comprobantes emitidos [pantalla].
- Filtros: texto libre (número o razón social, nombre de fantasía o tipo), período predefinido u "otro período" con fecha desde y hasta [script].
- Paginado del lado del servidor (página y tamaño de página) [script].
- Acciones por fila [script]: editar, duplicar, anular (abre el alta en modo anulación), crear nota de crédito o débito sobre el comprobante (modal), generar abono a partir del comprobante, eliminar (avisa si hay una cobranza única asociada y la borra también), enviar por mail, ver detalle en modal (cliente, depósito, documento, condición de venta, vendedor, tipo de cambio, observaciones, ítems, auditoría con usuario de alta y de modificación, "aplicado en", origen de integración y asiento).
- Exportación a archivo [script] e "Importación masiva" de facturas (simple o con ítems) [pantalla].
- **Impresión masiva** (modal) [pantalla]: fecha desde y hasta, tipo de comprobante, puntos de venta, hojas (Original, Duplicado, Original y duplicado) y formato (Unificado en un PDF o Individual). Devuelve un enlace de descarga.
- **Facturación rápida** ("venta mostrador", modal) [script]: fecha, razón social, condición IVA, tipo y número de documento, tipo de comprobante, condición de venta, importe e IVA único. Dos botones: guardar o emitir directo con CAE (`generarCaeRapido`). Si el importe viene con IVA, lo divide por 1 + alícuota antes de mandarlo.
- Modal de **nota de crédito o débito sobre un comprobante** [script]: muestra cliente, domicilio, tipo, condición de venta, punto de venta, fecha, modo y los ítems; si el original es FCE pide "Motivo" (Rechazo o Anulación). Botones: guardar borrador y emitir electrónica (o "de exportación" si el original era de exportación).

### 2.2 Alta y edición — `/comprobantese.aspx` (también `?ID=n`, `?ID=n&Anular=1`)

Bloques en orden [pantalla]:

| Bloque | Campos |
|---|---|
| Datos generales | Cliente (con alta rápida y botón "ARCA" que trae los datos del padrón por CUIT), Tipo de comprobante, casillas "Factura de Crédito Electrónica MiPyME" y "Emitir como consumidor final", Motivo (solo NC/ND FCE), Sistema de transmisión (solo FCE factura), Comprobante asociado (solo NC/ND FCE), Modo, Condición de venta, Punto de venta, Nro. de comprobante (solo modo talonario), Depósito, Vendedor, Orden de venta |
| Moneda | Moneda, Tipo de cambio, "Cancela en misma moneda" (SI/NO) |
| Período a imputar | Producto o servicio (Producto, Servicio, Producto y servicio), Fecha, Vencimiento del cobro, Serv. desde, Serv. hasta |
| Percepciones | Jurisdicción, Percepción IIBB %, Percepción IVA %, "Cálculo de percepción IVA RG 5329/2023" (Sí/No). Leyenda: CABA y Buenos Aires consultan el padrón de regímenes generales |
| Ítems | Cantidad, producto del catálogo o descripción libre, Precio unitario con IVA (o sin IVA según configuración), Bonificación %, IVA % (0, 2,5, 5, 10,5, 21, 27), Cuenta contable, Centro de costo. Grilla: #, cantidad, código, concepto, precio, bonif., IVA, cuenta, subtotal |
| Observaciones | Texto libre (se bloquea si es FCE) |
| Totales | Neto no gravado (editable), Neto gravado, No gravado/Exento, IVA, Percepción IVA, Percepción IVA 1,5 % RG 5329, Percepción IVA 3 % RG 5329, Percepción IIBB, Total; total en moneda principal o secundaria; ganancia neta (no en NC) |

Botones [pantalla]: Agregar ítem, Cancelar, Previsualizar en PDF, "Aceptar" (en modo electrónico se llama "Guardar borrador"), "Emitir factura electrónica", "Emitir factura electrónica de exportación". Al terminar abre un modal con: descargar PDF, imprimir, enviar por mail (para, asunto, mensaje), generar remito, cobrar ("Cobranza emitida" si fue automática) y los avisos de ARCA (observaciones) y de asientos.

### 2.3 Abonos — `/Abonos.aspx` y `/Abonose.aspx`

Facturación recurrente [pantalla]: tipo de abono (Único, un solo concepto; Detallado, varios conceptos), frecuencia (Anual, Semestral, Trimestral, Bimensual, Mensual, Quincenal), nombre, producto o servicio, condición de venta, moneda y tipo de cambio, fecha de inicio y de fin, estado (Activo, Inactivo), ítems (iguales a la factura), lista de clientes con cantidad y total por cliente, observaciones. Se puede crear un abono desde una factura existente (`generarAbono`). Según la ayuda, al cumplirse el período se factura con el botón "Facturar abonos" del módulo, filtrando por fecha de inicio y frecuencia, y puede generar factura electrónica o cotización [ayuda] (https://ayuda.contabilium.com/hc/es/articles/360012975494--C%C3%B3mo-genero-abonos-de-ventas-recurrentes, visto en el buscador: la ayuda bloquea la lectura automática).

### 2.4 Mi cuenta (lo que toca facturación)

| Pantalla | URL | Qué configura |
|---|---|---|
| Puntos de venta ARCA | `/modulos/miCuenta/sucursales.aspx` | Grilla: #, Punto, Alias, Fecha alta, Fecha baja, Por defecto, Para integraciones. Acciones: agregar punto (número), alias, eliminar, habilitar, marcar por defecto y por defecto para integraciones, domicilio del punto (provincia, ciudad, dirección, teléfono), y un selector por punto que cambia una "alícuota" del punto [script] (probablemente el IVA por defecto de ese punto, [inferido], confirmarlo mirando la grilla con un punto cargado). En planes chicos solo se permite un punto activo |
| Tipos de comprobantes | `/modulos/miCuenta/tiposComprobantes.aspx` | Factura A con leyenda "OPERACIÓN SUJETA A RETENCIÓN"; Factura A con leyenda "PAGO EN CBU INFORMADA" (excluyentes entre sí); Factura de crédito MiPyME con CBU de 22 dígitos |
| Formato de comprobantes | `/modulos/miCuenta/formatosComprobantes.aspx` | Plantilla del PDF: Default, Amarillo, Celeste, Negro, Blanco con gris, Rojo, Verde, Blanco 100 % |
| Condiciones de venta | `/modulos/miCuenta/condicionesVenta.aspx` y `condicionesVentase.aspx` | Nombre, Tipo (Contado, Crédito), Estado, Visible en POS offline, Por defecto, Cobranza automática (SI/NO) con forma de cobro (Débito, Depósito, Efectivo, Transferencia), banco y caja |
| Facturador automático | modal desde Mi cuenta (no hay página propia: `facturadorAutomatico.aspx` da 404) | Activar, días y qué integraciones facturar solas [script]. Bloqueado en Deutsch por falta de factura electrónica |
| Observaciones predeterminadas | `/modulos/miCuenta/seteosPorDefecto.aspx` | Texto por defecto en facturas, presupuestos, remitos y órdenes de pago |
| Envío de comprobantes | `/modulos/miCuenta/envioComprobantes.aspx` | Mail de respuesta, nombre del emisor, envío automático (ventas electrónicas, cobranzas, pagos) con mensaje, y SMTP propio (usuario, contraseña, servidor y puerto, SSL) |
| Actividades económicas | `/modulos/miCuenta/actividadesEconomicas.aspx` | Actividades del emisor; la principal se usa por defecto en los comprobantes (para IVA Simple) |
| Agente de percepción | `/modulos/miCuenta/percepciones.aspx` | Casillas IVA e IIBB, y enlace a jurisdicciones |
| IIBB | `/modulos/miCuenta/iibb.aspx` | Exento, número, tipo de inscripción (Local simplificado, Régimen general, Convenio multilateral), jurisdicciones de percepción y retención, y "Transparencia fiscal por jurisdicción" (inscripto sí/no y alícuota por provincia) |
| Preferencias generales | `/modulos/miCuenta/preferenciasGenerales.aspx` | Vencimiento de cobro por defecto (1 a 90 días), copias del PDF a imprimir (1 a 3), "usar fecha para facturación de servicios" |
| Parámetros | `/modulos/miCuenta/parametros.aspx` | Decimales de precios (1 a 3), "utilizar precio unitario con IVA incluido", redondeo para aumentos masivos |

## 3. Entidades y campos

### 3.1 Comprobante de venta

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| Cliente | FK persona | Sí | | Su condición IVA define qué tipos se ofrecen (5.1) [script] |
| Tipo | código | Sí | FCA, FCB, FCC, FCM, NCA..NCM, NDA..NDM, FCE (Factura de exportación), NCE, NDE (exterior), COT, NCT (cotización, no fiscal) [pantalla][script] | M se oculta por fecha límite configurada [script] |
| Modo | código | Sí | E electrónica, T talonario preimpreso, O otro (forzado para COT y NCT) [script] | En E no se pide número: lo da ARCA. En T el número se sugiere con el próximo libre y se edita [script] |
| FCE MiPyME | bool | No | | Solo visible si hay CBU cargado y el tipo es A, B o C (factura, NC, ND) [script] |
| Sistema de transmisión | código | Si FCE factura | ADC Agente de depósito colectivo, SCA Transferencia al sistema de circulación abierta [pantalla] | Se manda en el mismo parámetro que el motivo [script] |
| Motivo NC/ND FCE | código | Si FCE NC/ND | R Rechazo, A Anulación, vacío "Otro motivo" (solo ND) [pantalla][script] | |
| Comprobante asociado | texto | Si FCE NC/ND | | |
| Forzar consumidor final | bool | No | | Solo si emisor y receptor son RI y la cuenta lo habilita: se factura B como si fuera CF [script] |
| Condición de venta | FK | Sí | | Puede disparar cobranza automática |
| Punto de venta | FK | Sí | | Error "su usuario no posee puntos de venta habilitados" si no hay [script] |
| Número | entero | Solo modo T | | |
| Depósito | FK | Sí | | Descuenta stock |
| Vendedor | FK usuario | No | | Si viene de una orden, se fija el de la orden |
| Orden de venta | FK | No | | No disponible en NC y ND |
| Moneda, tipo de cambio | FK, decimal | Sí | | Tipo de cambio distinto de 0 [script] |
| Cancela en misma moneda | bool | No | | Va a ARCA como CanMisMonExt |
| Concepto | 1, 2, 3 | Sí | Producto, Servicio, Producto y servicio | Exportación fuerza 3 [script] |
| Fecha, vencimiento del cobro | fecha | Sí | | Vencimiento = fecha + días del cliente o, si no tiene, de la cuenta [script] |
| Servicio desde y hasta | fecha | Si concepto 2 o 3 | | |
| Jurisdicción, % percepción IIBB, % percepción IVA, aplicar RG 5329 | | Según perfil | | 5.4 |
| Importe no gravado | decimal | No | | |
| Impuestos internos | decimal | No | | Campo condicional |
| Observaciones | texto | No | | Se completa con las predeterminadas y las de la moneda |
| CAE, vencimiento CAE, observaciones ARCA | | Salida | | |
| Integración, venta de integración, presupuesto origen | FK | No | | Trazabilidad |

### 3.2 Ítem del comprobante

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| Producto o descripción libre | FK o texto | Sí | |
| Cantidad | decimal | Sí | Mayor a 0 [script] |
| Precio unitario | decimal | Sí | Mayor a 0; con o sin IVA según la cuenta [script] |
| Bonificación % | decimal | No | Puede venir fija del cliente |
| IVA % | 0, 2,5, 5, 10,5, 21, 27 | Sí | Exportación fuerza 0 |
| Cuenta contable | FK | Solo con plan corporativo | |
| Centro de costo | FK | No | |
| Presentación y equivalencia | FK, decimal | No | Para productos con presentaciones (caja de 12, etc.) |

### 3.3 Abono

Tipo (único o detallado), frecuencia (A, S, T, B, M, Q), nombre, concepto, condición de venta, moneda, tipo de cambio, fecha inicio, fecha fin, estado (A, I), ítems, clientes con cantidad, observaciones [pantalla].

### 3.4 Punto de venta

Número, alias, fecha de alta, fecha de baja, por defecto, por defecto para integraciones, domicilio (provincia, ciudad, dirección, teléfono), activo, alícuota [pantalla][script].

### 3.5 Condición de venta

Nombre, tipo (Contado o Crédito), activa, visible en POS offline, por defecto, cobranza automática, forma de cobro, banco, caja [pantalla].

## 4. Flujos y estados

```mermaid
stateDiagram-v2
    [*] --> Borrador: Guardar borrador (modo E)
    [*] --> Registrado: Aceptar (modo T, talonario)
    Borrador --> Emitido: Emitir (ARCA aprueba: CAE)
    Borrador --> Borrador: ARCA rechaza (errores, queda editable)
    Emitido --> Emitido: ARCA aprueba con observaciones
    Emitido --> AnuladoPorNC: NC por el total
    Borrador --> [*]: Eliminar
    Registrado --> [*]: Eliminar
```

Emitir es en dos pasos [script]: primero se guarda (con la marca "emitir") y después se pide el CAE sobre el comprobante guardado. Si el CAE falla, el comprobante queda guardado sin CAE.

Conversiones:

```mermaid
flowchart LR
    P[Presupuesto] --> F[Factura]
    OV[Orden de venta] --> F
    I[Venta de integración] --> F
    F --> R[Remito PDF]
    F --> C[Cobranza automática]
    F --> A[Asientos]
    F --> NC[Nota de crédito: anular]
    F --> AB[Abono recurrente]
    AB -->|cada período| F
```

## 5. Reglas de negocio y cálculos

### 5.1 Qué tipo de comprobante corresponde

Contabilium arma la lista de tipos según la condición del emisor y del cliente [script]. Para Deutsch (RI):

| Cliente | Facturas y ND | NC | Además |
|---|---|---|---|
| Responsable Inscripto | A (y M si la cuenta lo tiene) | A, M | B si se marca "Emitir como consumidor final" |
| Monotributista | A, M | A, M | |
| Consumidor final, Exento, IVA no alcanzado | B | B | |
| Cliente del exterior (plan alto) | Factura de exportación, ND exterior | NC exterior | |
| Cualquiera | Cotización (no fiscal) | NC de cotización | |

Si el emisor fuera Monotributista o Exento, solo C [script]. La leyenda " (Op. sujeta a ret.)" se agrega al nombre de los tipos A si está activada en Mi cuenta [script]. La M se oculta si pasó una fecha límite configurada [script].

Esto coincide con la tabla de ARCA de condición IVA del receptor por clase (5.9.4), que es la que manda: Monotributo recibe A desde 2021.

### 5.2 Precio con IVA y totales

- La cuenta de Deutsch carga **precio unitario con IVA** [pantalla]. El neto sale de dividir por 1 + alícuota [script, en facturación rápida y en `calcularPrecioFinal`]. En exportación el IVA se fuerza a 0 y la etiqueta pasa a "Precio unit." [script].
- Los totales los calcula el servidor (`obtenerTotales`) con: percepción IIBB %, mínimo de percepción IIBB, percepción IVA %, importe no gravado, jurisdicción, si la percepción se autocalculó (CABA o Buenos Aires), tipo de cambio, condición del cliente y del emisor, tipo de comprobante y si aplica RG 5329 [script]. La fórmula exacta y el redondeo no se ven en el navegador.
- Devuelve: subtotal, no gravado, IVA, percepción IVA, percepción IVA RG 5329 al 1,5 % y al 3 %, percepción IIBB, total, total en moneda principal o secundaria y ganancia neta [script].

**Regla propuesta para nosotros** (compatible con ARCA, que redondea "Round Half Even" y tolera 0,01 por alícuota, ver 5.9.5):

1. Por línea: `neto_unit = precio_con_iva / (1 + alícuota)`; `neto_línea = round2(cantidad × neto_unit × (1 − bonif))`.
2. Por alícuota: `base = Σ neto_línea`; `iva = round2(base × alícuota)`.
3. `total = Σ bases + no gravado + exento + Σ iva + Σ tributos`.

Ejemplo (montos inventados): 2 remeras a $12.100 con IVA, 21 %, bonificación 10 %.
- Neto unitario 12.100 / 1,21 = 10.000. Neto de la línea 2 × 10.000 × 0,90 = 18.000.
- IVA 21 % = 3.780. Total 21.780 (igual a 2 × 12.100 × 0,90 = 21.780).
- Con una segunda línea de $1.105 con IVA al 10,5 % (neto 1.000, IVA 105): total 22.885, con dos objetos `AlicIva` (Id 5 base 18.000 importe 3.780; Id 4 base 1.000 importe 105).

Cuando el precio con IVA no divide justo (por ejemplo $999 al 21 %: neto 825,62, IVA 173,38, total 999,00), recalcular el IVA sobre la base redondeada puede dar un centavo de diferencia con el precio publicado. Hay que decidir si el centavo se absorbe en el neto (recomendado: el total del comprobante debe ser el que vio el cliente) [inferido, confirmar con el contador].

### 5.3 Vencimiento y período

- Vencimiento del cobro = fecha + días de validez del cliente; si el cliente no tiene, los días de la cuenta (Deutsch: 30) [script].
- Concepto Producto (1), Servicio (2) o Producto y servicio (3). Con 2 o 3, ARCA exige servicio desde, hasta y vencimiento de pago [ARCA]. Deutsch vende productos: concepto 1, sin fechas de servicio.

### 5.4 Percepciones

- Solo se muestran si el emisor es agente (Mi cuenta → Agente de percepción) y el cliente no es consumidor final; nunca si el emisor es monotributista [script].
- **IIBB:** se elige jurisdicción. Para Buenos Aires (ARBA) y CABA (AGIP) la alícuota sale del padrón de regímenes generales [script]:
  - Cliente en padrón con alícuota mayor a 0: se usa esa alícuota.
  - En padrón con 0: no se percibe (aviso).
  - No está en padrón, es RI y la jurisdicción es la del emisor: se aplica la alícuota máxima.
  - No está en padrón y no es RI, o está fuera de la jurisdicción: 0, carga manual opcional.
  - Cliente marcado exento de esa jurisdicción: no se calcula.
  - Hay un mínimo de percepción por jurisdicción; en moneda extranjera el mínimo se divide por el tipo de cambio [script]. [inferido] si la percepción da menos que el mínimo, no se percibe (confirmar con el contador).
  - Ejemplo: neto 18.000, alícuota de padrón 3 % → percepción IIBB 540; total 21.780 + 540 = 22.320.
- **IVA:** porcentaje manual.
- **RG 5329/2023:** percepción de IVA en ventas de cosas muebles a RI. Contabilium la muestra solo en A (FCA, NCA, NDA) cuando emisor y cliente son RI, el emisor es agente de percepción de IVA y se elige "Sí"; separa 3 % y 1,5 % [script]. [ARCA] la alícuota general es 3 % y 1,5 % para bienes gravados al 10,5 %; ver la norma en https://biblioteca.afip.gob.ar/dcp/REAG01005329_2023_02_20 (confirmar importes mínimos vigentes con el contador).
- En ARCA las percepciones van en el arreglo `Tributos` (5.9.3).
- **Deutsch hoy no es agente de percepción** [pantalla]: todo este bloque puede quedar para después.

### 5.5 Multimoneda

- Moneda y tipo de cambio por comprobante; el tipo de cambio no puede ser 0 [script]. Al cambiar de moneda se recalculan los precios de los ítems con el tipo de cambio [script]. Hay un "tipo de cambio global" editable que puede actualizar integraciones [pantalla].
- "Cancela en misma moneda" va a ARCA como `CanMisMonExt` (S o N) [ARCA]. Si el comprobante está en dólares y se cancela en dólares, el cliente paga en dólares; si no, en pesos al cambio del día de pago.
- Totales en moneda principal (pesos) cuando la moneda es otra [script].
- Ejemplo: factura en USD por 100 con IVA 21 % (neto 82,64, IVA 17,36) y cotización 1.200 → `MonId` DOL, `MonCotiz` 1200; total en pesos informado 120.000.
- Deutsch no tiene multimoneda activada [pantalla].

### 5.6 Anulación, NC y ND

- "Anular" abre el alta precargada desde el comprobante (cliente, modo, condición, ítems, percepciones, jurisdicción, atributo MiPyME) para emitir la NC por el total [script].
- Desde el listado se puede hacer NC o ND con el modal: si el original es electrónico, la NC también se emite electrónica [script].
- NC y ND no llevan orden de venta ni remito [script].
- Para ARCA, NC y ND deben informar el comprobante asociado (`CbtesAsoc`) o un período (`PeriodoAsoc`) [ARCA].

### 5.7 Factura de crédito electrónica MiPyME (FCE)

En Contabilium [pantalla][script]:
- Se habilita cargando el CBU (22 dígitos) en Tipos de comprobantes. Ahí aparece la casilla en facturas, NC y ND clase A, B y C.
- Factura FCE: pide **sistema de transmisión** (ADC o SCA). NC y ND FCE: piden **comprobante asociado** y **motivo** (Rechazo o Anulación; la ND también "otro").
- Con FCE las observaciones quedan bloqueadas.

En ARCA [ARCA] (manual WSFEv1 y micrositio https://www.afip.gob.ar/facturadecreditoelectronica/):
- Tipos: 201, 202, 203 (A); 206, 207, 208 (B); 211, 212, 213 (C).
- Se emite **un comprobante por pedido**; `FchVtoPago` obligatorio en la factura y no anterior a la fecha de emisión ni a la de presentación; fecha del comprobante entre 5 días antes y 1 después.
- `Opcionales` obligatorio: factura con **2101 (CBU, 22 dígitos)** o 2102 (alias 6 a 20 caracteres) y **27** (sistema de transmisión, SCA o ADC); NC y ND con **22** ("S" es de anulación, "N" no lo es) y sin CBU. En comprobantes que no son FCE no se informan 2101, 2102, 22 ni 27.
- NC y ND FCE asocian una factura FCE de la misma clase (201, 206 o 211), con fecha y CUIT del emisor; el asociado tiene que existir autorizado con esa fecha.
- El receptor tiene que tener domicilio fiscal electrónico y estar en el registro de empresas obligadas (grandes empresas); el CBU debe estar registrado en ARCA a nombre del emisor.
- **Umbral:** es obligatoria cuando el emisor es MiPyME, el receptor es una gran empresa obligada y el total es igual o mayor a **$5.549.862** (vigente desde el 14/04/2026, ver https://www.afip.gob.ar/facturadecreditoelectronica/). Debajo de ese monto se factura común.
- Plazos: el comprador tiene un plazo para aceptar o rechazar en el Registro de Facturas de Crédito Electrónicas; vencido, se considera aceptada (aceptación tácita). Verificar el plazo vigente en el micrositio antes de implementar [ARCA, a confirmar].

**Para Deutsch:** vende a minoristas y a mayoristas chicos; es improbable que facture a grandes empresas por más de $5,5 millones. Propuesta: no implementar FCE en la primera etapa y bloquear la emisión si se detecta el caso (pregunta 11.3).

### 5.8 PDF, impresión, envío y cobro automático

- Plantillas de color del PDF (8) [pantalla]; copias por defecto 1 a 3 [pantalla]; impresión masiva por rango de fechas con original, duplicado o ambos, unificada o individual [pantalla].
- Leyendas opcionales en Factura A: "OPERACIÓN SUJETA A RETENCIÓN" o "PAGO EN CBU INFORMADA" (excluyentes) [script].
- Observaciones por defecto en facturas, y observaciones por moneda [pantalla][script].
- Envío automático por mail al emitir (si está activo en Envío de comprobantes), con remitente y respuesta configurables y SMTP propio opcional [pantalla].
- Cobranza automática: si la condición de venta la tiene, al grabar se genera la cobranza con la forma de cobro, caja o banco de la condición [pantalla][script].
- **Obligatorio por ARCA en el PDF** (ver 5.9.6 y 5.9.7): QR, CAE y vencimiento, y en las facturas B a consumidor final el bloque de transparencia fiscal.

### 5.9 ARCA: emisión con WSFEv1

Fuente principal: manual del desarrollador de WSFEv1 (RG 4291, proyecto FE v4.0, revisión del 15/01/2025): https://www.afip.gob.ar/fe/documentos/manual-desarrollador-ARCA-COMPG-v4-0.pdf. Hay versiones posteriores del manual que fijan la obligatoriedad de la condición IVA del receptor; antes de programar, bajar la última de https://www.afip.gob.ar/ws/documentacion/ws-factura-electronica.asp.

#### 5.9.1 Puesta en marcha (una sola vez)

1. **Punto de venta**: crearlo en ARCA, "Administración de puntos de venta y domicilios", con sistema "RECE para aplicativo y web services" [ARCA]. Usar uno nuevo y exclusivo para nuestro sistema, distinto del que use Contabilium, así la numeración no choca.
2. **Certificado**: generar una clave privada y un pedido de certificado (CSR) con el CUIT de Deutsch; en producción se sube en "Administración de certificados digitales"; en homologación se usa el autoservicio WSASS [ARCA] (https://www.afip.gob.ar/ws/documentacion/certificados.asp).
3. **Autorización**: en "Administrador de relaciones de clave fiscal", asociar el certificado (computador fiscal) al servicio "Facturación electrónica" (wsfe) [ARCA].
4. Guardar clave privada y certificado cifrados (nuestro sistema ya tiene `ChannelCredential` con Fernet, ver sección 9).

#### 5.9.2 WSAA: token y firma

[ARCA] https://www.afip.gob.ar/ws/documentacion/wsaa.asp
- Se arma un "ticket de requerimiento de acceso" (XML `loginTicketRequest` versión 1.0 con `uniqueId`, `generationTime`, `expirationTime` y `service` = `wsfe`), se firma como CMS (PKCS#7) con el certificado y la clave, se codifica en base64 y se manda a `LoginCms`.
- URLs: homologación `https://wsaahomo.afip.gov.ar/ws/services/LoginCms`, producción `https://wsaa.afip.gov.ar/ws/services/LoginCms`.
- Devuelve `token` y `sign`, válidos unas 12 horas. Hay que **reutilizarlos** hasta que vencen: pedir otro con uno vigente da error ("el CEE ya posee un TA válido").
- Cada llamada a WSFEv1 lleva `Auth` = Token, Sign y Cuit del emisor.

#### 5.9.3 WSFEv1: métodos y URLs

[ARCA] Homologación `https://wswhomo.afip.gov.ar/wsfev1/service.asmx` (WSDL con `?WSDL`); producción `https://servicios1.afip.gov.ar/wsfev1/service.asmx`.

| Método | Para qué |
|---|---|
| `FEDummy` | Ver si ARCA está arriba (app, base y autenticación) |
| `FECompUltimoAutorizado(PtoVta, CbteTipo)` | Último número autorizado; el próximo es ese + 1 |
| `FECAESolicitar` | Pedir el CAE de uno o más comprobantes del mismo tipo y punto |
| `FECompConsultar(CbteTipo, PtoVta, CbteNro)` | Consultar un comprobante ya emitido (sirve para recuperar después de un corte) |
| `FEParamGetTiposCbte`, `GetTiposDoc`, `GetTiposIva`, `GetTiposMonedas`, `GetTiposTributos`, `GetTiposOpcional`, `GetTiposConcepto`, `GetPtosVenta`, `GetCotizacion`, `GetActividades`, `GetCondicionIvaReceptor` | Tablas de referencia |
| `FECompTotXRequest` | Máximo de comprobantes por pedido |

**Pedido `FECAESolicitar`** [ARCA]:
- Cabecera `FeCabReq`: `CantReg`, `PtoVta` (hasta 5 dígitos), `CbteTipo`.
- Detalle `FECAEDetRequest`: `Concepto` (1, 2, 3), `DocTipo`, `DocNro`, `CbteDesde` = `CbteHasta` (para A, C, M y FCE siempre iguales), `CbteFch` (aaaammdd), `ImpTotal`, `ImpTotConc` (no gravado), `ImpNeto`, `ImpOpEx` (exento), `ImpIVA`, `ImpTrib`, `FchServDesde`, `FchServHasta`, `FchVtoPago`, `MonId`, `MonCotiz`, `CanMisMonExt`, `CondicionIVAReceptorId`, `CbtesAsoc` (Tipo, PtoVta, Nro, Cuit, CbteFch), `Tributos` (Id, Desc, BaseImp, Alic, Importe), `Iva` (`AlicIva`: Id, BaseImp, Importe), `Opcionales` (Id, Valor), `Compradores`, `PeriodoAsoc` (FchDesde, FchHasta), `Actividades` (Id).
- Respuesta: por comprobante `Resultado` (A aprobado, R rechazado; P parcial en lotes), `CAE`, `CAEFchVto`, `Observaciones` (Code, Msg); y `Errors` y `Events` generales. Aprobado con observaciones también tiene CAE.

**Códigos que vamos a usar** [ARCA, confirmar con los `FEParamGet...` en homologación]:

| Tabla | Valores |
|---|---|
| Tipo de comprobante | 1 Factura A, 2 ND A, 3 NC A, 6 Factura B, 7 ND B, 8 NC B, 11 Factura C, 12 ND C, 13 NC C, 51 a 53 M, 201 a 213 FCE. La exportación (19, 20, 21) no va por WSFEv1 sino por WSFEX |
| Documento | 80 CUIT, 86 CUIL, 96 DNI, 99 sin identificar (con `DocNro` 0) |
| Alícuota IVA (`AlicIva.Id`) | 3 = 0 %, 9 = 2,5 %, 8 = 5 %, 4 = 10,5 %, 5 = 21 %, 6 = 27 % |
| Moneda | PES (cotización 1), DOL, 060 (euro) |
| Tributos | 1 impuestos nacionales, 2 provinciales, 3 municipales, 4 internos, 6 percepción de IVA, 7 percepción de IIBB, 99 otros |

#### 5.9.4 Condición IVA del receptor (RG 5616)

[ARCA] RG 5616/2024 (https://www.argentina.gob.ar/normativa/nacional/norma-407369/texto) y anexo del manual. El campo `CondicionIVAReceptorId` empezó opcional en abril de 2025; según la revisión del manual citada por fuentes secundarias, desde el **1/12/2026** el servicio rechaza los comprobantes que no lo traen. Hoy (9/12/2026) hay que mandarlo siempre.

| Id | Condición | Clases permitidas |
|---|---|---|
| 1 | IVA Responsable Inscripto | A/M, C |
| 4 | IVA Sujeto Exento | B, C |
| 5 | Consumidor Final | B, C |
| 6 | Responsable Monotributo | A/M, C |
| 7 | Sujeto No Categorizado | B, C |
| 8 | Proveedor del Exterior | B, C |
| 9 | Cliente del Exterior | B, C |
| 10 | IVA Liberado, Ley 19.640 | B, C |
| 13 | Monotributista Social | A/M, C |
| 15 | IVA No Alcanzado | B, C |
| 16 | Monotributo Trabajador Independiente Promovido | A/M, C |

Si se emite B a un RI "como consumidor final" (opción de Contabilium), se informa 5 [inferido: es lo que hace `forzarCF`; confirmar con el contador que Deutsch lo quiere].

#### 5.9.5 Validaciones que más pegan

[ARCA, manual 2.2.4]
- **Fecha**: concepto 1, hasta 5 días antes o después de hoy y dentro del mes de presentación; concepto 2 o 3, hasta 10 días. FCE: de 5 días antes a 1 día después.
- **Correlatividad**: `CbteDesde` tiene que ser el último autorizado + 1. Por eso el número se pide a ARCA justo antes de emitir, nunca se reserva antes.
- **Clase A y M**: `DocTipo` 80 (CUIT). Clase C: sin `Iva`, `ImpNeto` es el subtotal, `ImpIVA` y `ImpOpEx` en 0.
- **B a consumidor final**: hasta $10.000.000 se puede usar `DocTipo` 99 y `DocNro` 0; desde ese monto hay que identificar al comprador con CUIT, CUIL, CDI o DNI (RG 5700/2025, https://biblioteca.afip.gob.ar/dcp/REAG09005700_2025_05_26). Si se informa CUIT, CUIL o CDI en una B, ARCA lo verifica contra su padrón.
- **Sumas**: `ImpTotal` = `ImpTotConc` + `ImpOpEx` + `ImpNeto` + `ImpIVA` + `ImpTrib`; `ImpIVA` = suma de `AlicIva.Importe` y `ImpTrib` = suma de `Tributo.Importe`, con margen de error relativo de 0,01 % o absoluto de 0,01 por cantidad de alícuotas o de tributos. Una sola entrada por alícuota. Redondeo del servicio: Round Half Even.
- **Tributos**: si `ImpTrib` > 0, el arreglo es obligatorio; si es 0, no se manda.
- **Moneda**: PES con cotización 1.

#### 5.9.6 QR obligatorio (RG 4892)

[ARCA] https://www.arca.gob.ar/fe/qr/ y especificación https://www.arca.gob.ar/fe/qr/documentos/QRespecificaciones.pdf
- El QR codifica la URL `https://www.arca.gob.ar/fe/qr/?p=` seguida del JSON del comprobante en base64 (el ejemplo oficial todavía usa el dominio afip.gob.ar; los dos funcionan).
- JSON versión 1: `ver` (1), `fecha` (aaaa-mm-dd), `cuit` (emisor), `ptoVta`, `tipoCmp`, `nroCmp`, `importe` (total en la moneda del comprobante), `moneda` (PES, DOL…), `ctz` (1 en pesos), `tipoDocRec` y `nroDocRec` (si hay receptor identificado), `tipoCodAut` ("E" para CAE, "A" para CAEA), `codAut` (CAE, 14 dígitos).
- Ejemplo inventado: `{"ver":1,"fecha":"2026-12-09","cuit":30000000007,"ptoVta":5,"tipoCmp":6,"nroCmp":123,"importe":21780,"moneda":"PES","ctz":1,"tipoDocRec":99,"nroDocRec":0,"tipoCodAut":"E","codAut":76000000000000}`.

#### 5.9.7 Otras exigencias del comprobante

- **Transparencia fiscal al consumidor** (Ley 27.743, RG 5614/2024, https://www.argentina.gob.ar/normativa/nacional/norma-407183/texto): en las facturas a consumidor final, abajo a la izquierda, el título "Régimen de Transparencia Fiscal al Consumidor (Ley 27.743)" con "IVA Contenido" y "Otros Impuestos Nacionales Indirectos" y sus importes. Obligatorio desde el 1/4/2025 [ARCA]. Contabilium tiene en Mi cuenta → IIBB una sección "Transparencia fiscal por jurisdicción" para las leyendas provinciales [pantalla].
- Datos del emisor en el PDF (razón social, domicilio, CUIT, IIBB, inicio de actividades, condición IVA), letra y código del tipo, punto de venta y número con 5 y 8 dígitos, CAE y su vencimiento [ARCA, RG 1415 y RG 4291].

#### 5.9.8 Homologación y producción

- Homologación es un ambiente de prueba con datos ficticios: no tiene efecto fiscal, usa su propio certificado (WSASS) y sus propias URLs. Ahí se prueban todos los casos antes de pasar.
- Producción: el CAE es real e irreversible; un comprobante mal emitido solo se corrige con una NC.
- Recuperación ante cortes: si `FECAESolicitar` no responde, antes de reintentar se llama a `FECompUltimoAutorizado` y `FECompConsultar` para ver si el número quedó autorizado; si quedó, se guarda ese CAE y no se pide de nuevo [ARCA, manual 2.2.5].

#### 5.9.9 Ejemplo completo (montos inventados)

Factura B a consumidor final sin identificar, punto de venta 5, una línea de 2 × $12.100 con IVA 21 % y 10 % de bonificación:
- `FECompUltimoAutorizado(5, 6)` devuelve 122 → se pide el 123.
- `Concepto` 1, `DocTipo` 99, `DocNro` 0, `CbteDesde` = `CbteHasta` = 123, `CbteFch` 20261209, `ImpNeto` 18000, `ImpIVA` 3780, `ImpTotConc` 0, `ImpOpEx` 0, `ImpTrib` 0, `ImpTotal` 21780, `MonId` PES, `MonCotiz` 1, `CondicionIVAReceptorId` 5, `Iva` = [{Id 5, BaseImp 18000, Importe 3780}].
- Respuesta A con CAE y vencimiento: se guardan en el comprobante, se arma el QR y el PDF, y en el pie va el bloque de transparencia fiscal con IVA contenido $3.780.

## 6. Llamadas al servidor

| Método | Qué hace | Qué toca |
|---|---|---|
| `comprobantese.aspx/obtenerDatos` | Carga un comprobante para editar | lectura |
| `comprobantese.aspx/obtenerDatosAnulacion` | Carga un comprobante como NC que lo anula, con ítems y percepciones | lectura, ítems en sesión |
| `common.aspx/TieneCobranzaAutomatica` | Dice si la condición de venta cobra sola | lectura |
| `common.aspx/ObtenerUltimoTipoFacturacionCliente` | Sugiere el último tipo usado con ese cliente | lectura |
| `common.aspx/obtenerProxNroComprobante` | Próximo número para tipo y punto (talonario) | lectura |
| `common.aspx/esClienteExterior` | Habilita tipos de exportación | lectura |
| `common.aspx/ObtenerDatosAfipPersona` | Trae razón social y condición del padrón de ARCA por CUIT | consulta externa |
| `common.aspx/ConsultarPadronARBA`, `ConsultarPadronAGIP` | Alícuota de percepción IIBB del cliente | consulta externa |
| `common.aspx/consultarInfoImpuesto` | Mínimo no imponible y alícuota máxima de la jurisdicción | lectura |
| `comprobantese.aspx/agregarItem`, `agregarItemEdicion`, `eliminarItem`, `obtenerItems` | Ítems en una lista temporal de la sesión | sesión |
| `comprobantese.aspx/obtenerTotales` | Calcula todos los totales en el servidor | cálculo |
| `comprobantese.aspx/actualizarPreciosPorCambioDeMoneda`, `actualizarTipoDeCambio`, `ObtenerObservacionesPorMoneda` | Multimoneda | sesión, lectura |
| `comprobantese.aspx/obtenerOrdenesVenta`, `CargarOrdenVenta` | Lista órdenes del cliente y copia ítems, moneda, tipo de cambio, depósito y vendedor | sesión |
| `comprobantese.aspx/guardar` | Graba el comprobante (borrador o talonario) | comprobante, stock, cobranza automática |
| `comprobantese.aspx/generarCae` | Pide el CAE a ARCA para un comprobante guardado | CAE, PDF, envío |
| `comprobantese.aspx/GenerarAsientosContables` | Asientos del comprobante (plan corporativo) | contabilidad |
| `comprobantese.aspx/enviarComprobanteAutomaticamente` | Manda el PDF por mail | mail |
| `comprobantese.aspx/previsualizar` | Arma un PDF sin emitir | archivo |
| `comprobantese.aspx/generarCaeRapido`, `guardarRapido` | Facturación rápida | comprobante, CAE |
| `comprobantesv.aspx/generarRemito` | PDF de remito a partir de la factura | archivo |
| `comprobantes.aspx/getResults`, `export` | Listado y exportación | lectura |
| `comprobantes.aspx/ObtenerComprobanteParaNC`, `guardarNC`, `generarCAENC` | NC o ND desde el listado | comprobante, CAE |
| `comprobantes.aspx/imprimirMasivamente` | PDF masivo original y duplicado | archivo |
| `comprobantes.aspx/generarAbono` | Crea un abono desde la factura | abono |
| `comprobantes.aspx/tieneCobranzaUnicaAsociada`, `delete` | Borrado (arrastra la cobranza única) | comprobante, cobranza |
| `pdfGenerator.ashx?file=...&year=...&idComprobante=...` | Descarga del PDF (también `tipoDeArchivo=remito`) | archivo |
| `abonose.aspx/guardar`, `obtenerItems`, `agregarItem`, `eliminarItem`, `obtenerTotales`, `ObtenerClientes`, `actualizarPreciosPorCambioDeMoneda`; `abonos.aspx/getResults`, `delete`, `export` | Abonos | abono |
| `sucursales.aspx/agregarPunto`, `guardarAlias`, `eliminarPunto`, `HabilitarPuntoVenta`, `GuardarPorDefecto`, `GuardarPorDefectoIntegraciones`, `obtenerPuntos` (GET), `CambiarAlicuotaPDV`, `guardarDomicilioPuntoVenta`, `ObtenerPlanActual` | Puntos de venta | configuración |
| `tiposComprobantes.aspx/guardar` (cbu, conLeyenda, sujetoARetencion, ocultarFacM) | Tipos especiales | configuración |
| `formatosComprobantes.aspx/guardar` (template) | Plantilla del PDF | configuración |
| `condicionesVentase.aspx/guardar`, `condicionesVenta.aspx/getResults`, `delete`, `GuardarPorDefecto`, `export` | Condiciones de venta | configuración |
| `facturadorAutomatico.aspx/guardar` (usaFacturador, dias, integraciones) | Facturador automático | configuración |
| `percepciones.aspx/guardar` (IVA, IIBB) e `iibb.aspx/guardar` (jurisdicciones) | Agente de percepción | configuración |

## 7. Permisos

- Contabilium consulta permisos en el servidor por página, módulo y acción: crear, editar, eliminar y acciones propias [script]. No se pudo ver la matriz de permisos de usuarios desde los scripts (queda para 08-reportes-configuracion).
- El usuario solo ve los puntos de venta que tiene habilitados; sin ninguno no puede grabar [script].
- El vendedor por defecto es el usuario adicional que está facturando [script].
- El plan limita la cantidad de comprobantes y de puntos de venta [script].

Propuesta para nuestro sistema: permisos `issue_invoice` (emitir con CAE), `issue_credit_note` (anular o NC), `manage_fiscal_settings` (puntos de venta, certificado, leyendas) y ver comprobantes para todos los que ven pedidos.

## 8. Efectos en otros módulos

| Módulo | Efecto |
|---|---|
| Stock | La factura descuenta del depósito elegido; la NC lo devuelve [inferido: el depósito es obligatorio en la factura y la NC hereda el depósito; confirmar con 06-inventario] |
| Cobranzas | Si la condición de venta tiene cobranza automática, se crea la cobranza con la forma de cobro, caja o banco configurados [script] |
| Cuenta corriente | La factura suma deuda del cliente y la NC la resta; la cobranza la cancela (ver 03) |
| Contabilidad | Con plan corporativo, asiento automático al emitir [script]; Deutsch no tiene el módulo contable |
| Órdenes de venta | La orden queda vinculada a la factura y le fija moneda, depósito y vendedor [script] |
| Reportes | IVA Ventas, Libro IVA Digital, Percepciones, Ventas por punto de venta, por condición, Turnos PDV [pantalla] |
| Integraciones | La factura puede nacer de una venta online y guarda su id; el facturador automático lo hace solo [script] |

## 9. Comparación con nuestro sistema

Hoy no facturamos: el pedido se marca "Facturado en Contabilium" a mano con el número de comprobante (`apps/sales/manual.py`, `_set_invoice`), y eso libera la reserva de stock y alimenta reportes y alertas (`apps/reports/queries.py`, `apps/sales/tasks.py`). El diseño ya previó la factura como un `SalesDocument` más (`specs/base-sistema/design.md`, punto "Invoicing (F-02)").

| Funcionalidad | Estado | Dónde | Qué hay que hacer |
|---|---|---|---|
| Documento factura, NC y ND | Existe el tipo, sin uso | `apps/sales/models.py` (`DocType.INVOICE`, `CREDIT_NOTE`, `DEBIT_NOTE`; `related_document`) | Usarlo: factura relacionada al pedido; NC relacionada a la factura |
| Numeración interna | Existe | `apps/sales/numbering.py` (secuencias de Postgres por tipo) | Se mantiene como número interno. El número fiscal es otro: por punto de venta y tipo, y lo da ARCA (último autorizado + 1). Va en campos nuevos, no en la secuencia |
| Datos fiscales | Existe un JSON vacío | `SalesDocument.fiscal` | Pasar a columnas (punto de venta, tipo ARCA, número fiscal, CAE, vencimiento CAE, resultado, observaciones, condición IVA del receptor, moneda y cotización) para poder filtrar y poner restricciones de unicidad |
| Líneas con alícuota | Existe | `SalesLine.vat_rate`, `discount`, `line_total` | Adaptar: el canal minorista guarda precios con IVA y no separa el IVA (`recalculate_totals` solo lo separa en mayorista). Hace falta un cálculo fiscal único (5.2) para todos los canales |
| Totales | Parcial | `SalesDocument.recalculate_totals` | Nuevo servicio de totales fiscales: neto por alícuota, IVA, no gravado, exento, tributos; redondeo ROUND_HALF_EVEN o HALF_UP según se acuerde, verificado contra el margen de ARCA |
| Envío | Existe como importe | `SalesDocument.shipping_total` | Decidir cómo se factura el envío: línea aparte gravada al 21 % (recomendado) |
| Cliente: documento y condición IVA | Parcial | `apps/customers/models.py` (`TaxIdType` CUIT, DNI, CF; `VatCondition` RI, MONOTRIBUTO, EXENTO, CF) | Agregar CUIL y CDI, las condiciones que faltan de la tabla RG 5616 (no categorizado, exterior, IVA no alcanzado, monotributo social…) y el mapeo a los Id de ARCA. Domicilio fiscal ya existe (`Address.Kind.FISCAL`) |
| Precios con o sin IVA | Existe | `apps/pricing/models.py` (`PriceList.prices_include_vat`, `PriceListItem.vat_rate`) | Sirve tal cual para saber si el precio de la línea incluye IVA |
| Moneda | Parcial | `apps/core/models.py` (`CURRENCY_CHOICES` ARS y USD) | Agregar cotización por documento y "cancela en misma moneda" si algún día se factura en dólares. Hoy no hace falta |
| Pagos y "cobrado" | Existe | `apps/sales/payments.py`, `Payment` | Equivale a la cobranza automática por condición de venta; no hay que copiar ese mecanismo |
| Credenciales cifradas | Existe | `apps/integrations/models.py` (`ChannelCredential`, Fernet) | Guardar certificado, clave privada y el último token y firma de WSAA en un canal `arca`, como prevé el diseño (punto 8 de `specs/base-sistema/design.md`) |
| Padrón de ARCA para autocompletar cliente | No existe | previsto en M8-03 (`specs/tienda-mayorista/requirements.md`) | Comparte certificado y WSAA con la facturación; conviene hacerlo en el mismo entregable |
| Devoluciones | Existe | `apps/sales/returns.py`, `ReturnInfo.adjusted_in_contabilium` | Cuando facturemos, "ajustar" una devolución pasa a ser emitir la NC |
| Auditoría | Existe | `apps/audit/` | Registrar emisión, rechazos y NC |
| Puntos de venta ARCA | Nuevo | | Modelo simple: número, nombre, activo, por defecto, uso (manual, Tiendanube, ML, mayorista) |
| PDF fiscal con QR y transparencia fiscal | Nuevo | | Plantilla única de Deutsch (no hace falta elegir colores) |
| Envío por mail | Parcial | `apps/wholesale/mail.py` y mails de pedidos | Adjuntar el PDF al mail que ya sale al confirmar o despachar |
| Facturación automática de ventas online | Nuevo | `apps/sales/states.py` (estados), `apps/sales/tasks.py` | Emitir al pasar a "pagado" (o a "despachado"), con cola y reintentos idempotentes |
| Impresión masiva | Nuevo, baja prioridad | | Un PDF con las facturas de un rango; solo original |
| Abonos | No aplica | | Deutsch no factura servicios recurrentes |

## 10. Fuera de alcance y descartes

| Funcionalidad de Contabilium | Decisión | Motivo |
|---|---|---|
| Talonario preimpreso (modo T) | Descartar | Deutsch es RI y emite electrónico; no hay talonarios en papel |
| Factura M | Descartar | Solo para RI con observaciones de ARCA; Contabilium ya la oculta en la cuenta |
| Factura de exportación (WSFEX) | Descartar por ahora | No hay ventas al exterior |
| Cotización y NC de cotización (no fiscales) | Descartar | Para eso están los pedidos y presupuestos del sistema |
| Abonos (facturación recurrente) | Descartar | Deutsch vende productos, no suscripciones |
| Percepciones IIBB, IVA y RG 5329 | Postergar | Deutsch no es agente de percepción (pregunta 11.4) |
| FCE MiPyME | Postergar con bloqueo | Improbable por el tipo de cliente; si aparece el caso, avisar y no emitir (11.3) |
| Plantillas de colores y "Blanco 100 %" | Descartar | Una plantilla con la marca alcanza |
| SMTP propio por cuenta | Descartar | El sistema ya manda mails con su propio proveedor |
| Asientos contables desde la factura | Fuera de este documento | Va con 07-contabilidad, si se hace |
| Facturación rápida (venta mostrador) | Descartar | El pedido manual del sistema cumple ese rol |
| CAEA (autorización anticipada) | Descartar | Es para alto volumen o contingencia; CAE en línea alcanza |
| Leyendas "Op. sujeta a retención" y "Pago en CBU informada" | Postergar | Solo para Factura A a agentes de retención; agregar si el contador lo pide |

## 11. Preguntas abiertas

1. **¿Quién factura hoy y con qué?** La cuenta de Contabilium no tiene factura electrónica activa. ¿Deutsch factura en otro lado (ARCA "Comprobantes en línea", otro sistema) o todavía no factura las ventas online? Recomendación: averiguarlo antes de nada; define qué punto de venta y qué numeración están en uso.
2. **Momento de facturar** las ventas de Tiendanube y Mercado Libre: ¿al cobrar o al despachar? Recomendación: al confirmarse el pago, porque así lo exige el plazo de emisión (dentro de los 5 días) y Mercado Libre pide la factura en la venta.
3. **FCE MiPyME**: ¿hay algún cliente gran empresa que compre por más de $5,5 millones? Recomendación: no implementarla y bloquear ese caso.
4. **Percepciones**: ¿Deutsch fue designado agente de percepción de IIBB (ARBA, AGIP u otra) o de IVA (RG 5329)? Recomendación: confirmarlo con el contador; hoy figura que no.
5. **Envío y descuentos**: ¿el envío se factura como línea aparte al 21 %? ¿Los cupones de Tiendanube se prorratean en las líneas o van como bonificación? Recomendación: envío como línea, descuentos como bonificación por línea.
6. **Diferencia de centavos** entre el precio publicado con IVA y el total recalculado: ¿se absorbe en el neto? Recomendación: sí, el total del comprobante tiene que ser el cobrado.
7. **Facturas A en ventas online**: si un cliente de Tiendanube pide factura A, ¿de dónde sale el CUIT? Recomendación: campo en el checkout o en el pedido y validación contra el padrón de ARCA antes de emitir.
8. **Convivencia con Contabilium**: si Contabilium sigue llevando la contabilidad o el IVA, ¿hay que pasarle las facturas que emitamos? Recomendación: decidirlo con el contador; si hace falta, exportar el libro de IVA ventas o usar la importación masiva de facturas de Contabilium.
9. **RI facturado como consumidor final**: ¿Deutsch quiere la opción de Contabilium de emitir B a un RI? Recomendación: no, emitir A siempre que el cliente sea RI.

## 12. Tickets propuestos

### F-1 · Emisión de facturas electrónicas con ARCA (XL)

**Alcance:** canal `arca` con certificado y clave cifrados; cliente WSAA con caché de token y firma; cliente WSFEv1 (`FEDummy`, `FECompUltimoAutorizado`, `FECAESolicitar`, `FECompConsultar`, tablas de parámetros); modelo de punto de venta; campos fiscales del documento; servicio de totales fiscales (5.2); emisión de Factura A y B desde un pedido, con reglas de tipo por condición IVA (5.1 y 5.9.4), consumidor final identificado desde $10.000.000, concepto 1; manejo de rechazos y observaciones; recuperación ante cortes; permisos; auditoría. Todo probado primero en homologación.

**Criterios de aceptación:**
- En homologación se emiten una Factura A a un RI y una Factura B a consumidor final, y `FECompConsultar` devuelve los mismos importes y CAE que guardamos.
- Un pedido con dos alícuotas (21 % y 10,5 %) y bonificación genera un `Iva` con dos entradas cuyas sumas cierran con `ImpTotal` sin error 10023.
- Si se corta la respuesta de ARCA después de autorizar, el reintento no pide un número nuevo: recupera el CAE con `FECompConsultar`.
- Un cliente RI sin CUIT no se puede facturar A; una B de $10.000.000 o más sin documento se bloquea antes de llamar a ARCA.
- Siempre se envía `CondicionIVAReceptorId` y una combinación inválida se frena en nuestro sistema con un mensaje claro.
- El token de WSAA se reutiliza mientras está vigente (una sola llamada a `LoginCms` en 12 horas de pruebas).
- El pedido queda marcado como facturado con el número fiscal y deja de figurar como pendiente en alertas y reportes.

**Dependencias:** pregunta 11.1; certificado y punto de venta dados de alta por Deutsch o su contador.

### F-2 · Comprobante PDF, envío y facturación automática de ventas online (L)

**Alcance:** PDF fiscal con la marca de Deutsch (datos del emisor, letra y código, punto y número, CAE y vencimiento, QR RG 4892, bloque de transparencia fiscal Ley 27.743); descarga desde el pedido; adjunto en el mail al cliente; emisión automática al pagarse un pedido de Tiendanube o Mercado Libre (cola con reintentos e idempotencia) y subida de la factura a Mercado Libre si el canal lo admite; reimpresión de un rango en un PDF.

**Criterios de aceptación:**
- El QR del PDF, leído con el celular, abre la página de ARCA con los datos del comprobante (probado con uno de homologación).
- Una factura B a consumidor final muestra "IVA Contenido" igual al IVA del comprobante.
- Un pedido de Tiendanube pagado queda facturado solo en menos de 5 minutos; si ARCA está caída, se reintenta y aparece una alerta si sigue sin CAE a la hora.
- Dos eventos de "pagado" para el mismo pedido generan una sola factura.
- El cliente recibe el mail con el PDF adjunto.

**Dependencias:** F-1; preguntas 11.2 y 11.5.

### F-3 · Notas de crédito y débito, y devoluciones (M)

**Alcance:** NC total o parcial (por líneas) desde una factura, con `CbtesAsoc`; ND por diferencia de precio o envío; la devolución registrada genera la NC en vez de marcar "ajustado en Contabilium"; reglas de tipo (la NC hereda la clase de la factura); PDF y mail igual que F-2.

**Criterios de aceptación:**
- Anular una factura emite una NC por el total con el comprobante asociado, y la factura queda marcada como anulada.
- Una devolución de una línea de tres genera una NC solo por esa línea, con su IVA.
- No se puede hacer una NC por más de lo facturado neto de NC anteriores.
- En homologación, la NC aprobada aparece en `FECompConsultar` con el asociado correcto.

**Dependencias:** F-1.

Postergados (sin ticket hasta que las preguntas 11.3 y 11.4 digan lo contrario): percepciones IIBB e IVA, FCE MiPyME, multimoneda en facturas, leyendas especiales de Factura A.
