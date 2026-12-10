# 03. Cobranzas y cuenta corriente

Relevado el 2026-12-09 con el navegador lateral sobre la cuenta real de Deutsch, solo con GET: HTML de `cobranzas.aspx`, `cobranzase.aspx`, `modulos/reportes/cc.aspx`, `saldosClientes.aspx`, `cobranzasPendientes.aspx`, `modulos/miCuenta/avisosVencimiento.aspx`, `condicionesVenta.aspx` y sus scripts (`cobranzas.js`, `tesoreria/cheques.js`, `common.js`, `reportes/cc.js`, `reportes/saldosClientes.js`, `reportes/cobranzasPendientes.js`, `miCuenta/alertas.js`, `miCuenta/condicionesVentas.js`), más la ayuda pública (leída en el navegador porque ayuda.contabilium.com rechaza la descarga automática). No se llamó ningún método de servidor. La cuenta no tiene cobranzas, así que el listado con datos y las respuestas del servidor no se vieron: lo que dependa de eso está marcado [inferido].

## 1. Resumen

- El **recibo (RC)** registra que un cliente pagó: qué comprobantes cancela (facturas, notas de débito, y notas de crédito que restan), con qué formas de cobro (efectivo a una caja, transferencia/depósito/débito a un banco, cheque de terceros) y qué retenciones le hicieron.
- Permite **imputación parcial** (cobrar parte de una factura), **varios comprobantes y varias formas en un recibo**, **cobranza a cuenta** (sin factura todavía) y **dejar el sobrante a cuenta** si se cobró de más.
- La **cuenta corriente** del cliente se arma sola: facturas y notas de débito suman deuda; recibos, notas de crédito y retenciones la bajan. De ahí salen saldos por cliente, deuda pendiente por antigüedad y avisos de vencimiento por email.
- Para Deutsch importa sobre todo en mayorista (clientes con cuenta corriente y cheques); en minorista el cobro es inmediato y lo genera la **condición de venta con cobranza automática**.

## 2. Pantallas

### 2.1 Cobranzas realizadas (`/cobranzas.aspx`)

| Aspecto | Detalle |
|---|---|
| Para qué | Listado de recibos emitidos. Con la cuenta vacía muestra "Aún no has creado ninguna cobranza" y los botones "Crea una cobranza" y "Administra tus condiciones de venta" [pantalla] |
| Filtros | Cliente (`idPersona`), texto libre (`condicion`), período (`periodo`), fecha desde y hasta; paginado (`page`, `pageSize`) [script: `cobranzas.aspx/getResults`] |
| Columnas | No visibles con la cuenta vacía. Por la exportación: razón social, documento, código, fecha, tipo, número, moneda, importe total neto, observaciones de la venta, observaciones, integración, ID de venta de la integración [ayuda](https://ayuda.contabilium.com/hc/es/articles/360012975154) |
| Acciones | Nuevo, ver/editar (`cobranzase.aspx?ID=`), eliminar (`cobranzas.aspx/delete`, confirma "¿Está seguro que desea eliminar el recibo ...") [script]. "Otras acciones → Aplicar cobranzas a cuenta" [ayuda](https://ayuda.contabilium.com/hc/es/articles/360016549733) |
| Exportación | `cobranzas.aspx/export` con `tipo`: **Simple** (columnas de arriba) o **Detallada** (agrega importe total, comprobante e importe imputado, una fila por comprobante cobrado) [script] [ayuda] |
| Detalle rápido | Modal "Comprobantes cobrados / Formas de cobro / Devolución / Retenciones sufridas" con IMPORTES, RETENCIONES y TOTAL, imprimir y descargar [pantalla: `modalCommonFCobranza`] |

### 2.2 Alta y edición de cobranza (`/cobranzase.aspx`, `?ID=` edita, `?IDComprobante=` arranca con esa factura)

Cuatro bloques en una sola página [pantalla]:

| Bloque | Campos | Notas |
|---|---|---|
| Datos generales | * Cliente, * Fecha, * Tipo de comprobante (solo **RC**), punto de venta, * Nro. Recibo (8 dígitos con ceros a la izquierda), Moneda y Tipo de cambio | Al elegir punto de venta o tipo trae el próximo número (`common.aspx/obtenerUltimoNroRecibo(tipo, idPunto)`) [script]. "Las formas de pago sólo serán en la moneda seleccionada" [pantalla] |
| Comprobantes a cobrar | * Comprobante (desplegable de pendientes del cliente + "Cobranza a cuenta"), * Importe, Saldo | Tabla: #, Comprobante, Importe, Importe en moneda del comprobante. Pie: TOTAL A COBRAR y, si la moneda no es la principal, TOTAL A COBRAR EN MONEDA PRINCIPAL [pantalla] |
| Forma de cobro | * Forma (Cheque, Débito, Depósito, Efectivo, Transferencia; en edición de recibos viejos también "Nota de credito"), * Banco, * Caja, * Cheques (+ "nuevo cheque"), * Notas de crédito, Nro Referencia, * Importe, * Comprobante asociado | Tabla: #, Forma, Nro Referencia, Importe. Pie: SUBTOTAL [pantalla] |
| Retenciones sufridas | * Tipo (Ganancias, IIBB, IVA, SUSS, Seg. e Hig, Sellos), * Jurisdicción (solo IIBB), * Nro Certificado, * Importe, * Fecha | Tabla: #, Tipo, Nro Certificado, Importe. Pie: SUBTOTAL y **SALDO RESTANTE** [pantalla] |
| Datos complementarios | Observaciones; usuario alta y usuario modifica | |
| Botones | Cancelar, Imprimir (previsualizar PDF), Aceptar | |

Modales [pantalla]:

- **Pago excedido**: "La cobranza ha excedido el monto del comprobante. ¿Desea dejar el sobrante a cuenta? Si / No".
- **Nuevo Cheque**: Emisor, * Nombre del Banco, * Número, * Fecha de emisión, * Fecha de cobro, * Fecha de vencimiento, * Importe, Observaciones, Adjuntar foto.
- **Comprobante emitido correctamente**: Enviar por email (Para, separadas por coma; Asunto; Mensaje), Descargar, Imprimir.
- **Visualización del recibo** (previsualizar): Imprimir, Descargar.
- Avisos de bloqueo: "no se podrán editar porque la Cobranza se encuentra Conciliada desde el módulo de Tesorería -> Cajas" y "no se podrán editar porque la cobranza utiliza saldo a favor". También "Se eliminaron algunas formas de cobro por estar desactivada para la fecha" (caja o banco inactivo a esa fecha).

### 2.3 Cuenta corriente (`/modulos/reportes/cc.aspx`)

| Aspecto | Detalle |
|---|---|
| Filtros | * Cliente/Proveedor; **Ver como** Cliente (1) o Proveedor (0); **Modo** por fecha de emisión (E) o fecha contable (C); fecha desde y hasta ("Fecha hasta debe ser mayor a Fecha desde"); **Moneda / Ver saldos**: PT pesos total (incluye dólares convertidos), DT dólares total (incluye pesos convertidos), PO solo comprobantes en pesos, DO solo comprobantes en dólares; check "ver sólo comprobantes pendientes" [pantalla] [script] |
| Vista simple (`common.aspx/getResultsCtaCteSimple`) | Fecha, Tipo, Comprobante, Descripción, Mda. original, T. de cambio, Moneda, Importe, Pendiente, **Saldo acumulado**. Si hay muchos movimientos: "Mostrando últimos 50 movimientos" con fila "Saldo de inicio". Pie "Saldo Final" [pantalla] |
| Vista detallada | Comprobante, Observaciones, Fecha, Comprobante aplicado, Fecha cobro, Importe, Cobrado, Total: cada factura con debajo las cobranzas que la cancelan [pantalla] |
| Totales por moneda | Modal "Moneda / Saldo" con saldo en moneda principal y secundaria y "Ver detalle" por comprobante con su tipo de cambio (`common.aspx/obtenerSaldoPorMoneda`) [script] |
| Nota al pie | "El presente saldo corresponde a los tipos de cambio guardados en los respectivos comprobantes" [pantalla] |
| Acciones | Buscar; Exportar a Excel (`ExportarCC`, `ExportarCCSimple`) o PDF (`ExportarCCPDF`, `ExportarCCSimplePDF`); **Enviar cuenta corriente** por email (`common.aspx/EnviarCC`: para, asunto, mensaje, mismos filtros). Click en cada comprobante abre su modal (factura, recibo o pago) [script] |

### 2.4 Saldos de clientes (`/modulos/reportes/saldosClientes.aspx`)

| Aspecto | Detalle |
|---|---|
| Filtros | Cliente, Fecha hasta, Moneda, Tags del cliente [pantalla] [script: `getResults(idPersona, idMoneda, fechaHasta, tags)`] |
| Columnas | Cliente, Documento, Saldo; fila de totales [pantalla] |
| Detalle | Al abrir un cliente: su cuenta corriente (simple: Fecha, Tipos, Comprobante, Descripción, Importe, Pendiente, Saldo; o detallada) [pantalla] |
| Acciones | Exportar; selección masiva y **Enviar consulta de pago** (`envioMailMasivo`): asunto y mensaje predefinido "Se consulta fecha de pago para la/s factura/s:", debajo se agrega solo el detalle de deuda [pantalla] [script] |

### 2.5 Cobranzas pendientes (`/modulos/reportes/cobranzasPendientes.aspx`)

| Aspecto | Detalle |
|---|---|
| Filtros | Cliente, Estado (Por vencer / Vencidas), Usuario vendedor, Fecha desde y hasta ("La fecha desde es mayor a la fecha hasta"), texto libre, **Agrupar por cliente** [pantalla] |
| Columnas | check, Estado (badge Vencida o Por vencer), Fecha, Venc., Cliente (razón social y documento), Nro Factura (abre la factura), Moneda, Importe, IVA, Total, Saldo (en moneda secundaria si corresponde), botón **Cobrar** que abre `/cobranzase.aspx?IDComprobante=` [pantalla] |
| Agrupado | Cliente, Cant. facturas, Moneda, Importe, IVA, Total, Saldo [pantalla] |
| Totales | "Total: $ X" y, si hay, "Total: U$S Y" [pantalla] |
| Ver calendario | Una fila con la deuda total por tramo: POR COBRAR (No vencido) y VENCIDO en 1 a 7, 8 a 15, 16 a 30, 31 a 60, 61 a 90, 91 a 120 y 121 o más días; cada celda importe y (cantidad) (`obtenerCalendario`, sin filtros) [pantalla] [script] |
| Acciones | Exportar (`export`, `exportFactura`); **Enviar consulta de pago** masiva; **Generar cobranza** masiva (solo sin agrupar) [script] |
| Cobranza masiva | Modal: * Fecha de cobranza, * Nro. Recibo (punto de venta), Nro de referencia, * Forma de pago (Depósito, Efectivo, Transferencia), * Caja (si efectivo) o * Banco (si no), * Tipo de cambio. Llama `generarCobranza(ids, idPunto, fechaDesde, fechaHasta, fechaCobranza, formaDePago, idBanco, idCaja, referencia, tipoCambio)` [script]. Genera un recibo por comprobante por el saldo total [inferido: ¿uno por factura o uno por cliente? La ayuda dice "el punto de venta que quedará asociado a cada cobranza"] |

### 2.6 Avisos de vencimiento (`/modulos/miCuenta/avisosVencimiento.aspx`)

"Le enviaremos a tus clientes un email avisando la proximidad del vencimiento de las facturas con su número, saldo y fecha de vencimiento" [pantalla]. Tres avisos (1er, 2do, 3er), cada uno: activo (check), modalidad **antes** o **después** del vencimiento, cantidad de días, asunto y mensaje (editor HTML). Se envían con el remitente y el email de respuesta configurados en Mi cuenta. Guarda una lista `{TipoAlerta, Activa, ModoDeEnvio (1 antes, 0 después), CantDias, Asunto, Mensaje}` (`avisosVencimiento.aspx/guardar`). Valida "Debe configurar todos los parámetros del primer aviso" si está activo sin asunto o mensaje [script: `miCuenta/alertas.js`].

Relacionado, en la misma familia de configuración: **envío automático de cobranzas** ("Configuración: envío automático de cobranzas", asunto y mensaje). Si está activo, al guardar un recibo se manda solo por email (`hdnEnvioCR = 1` → `EnviarCobranzaAutomaticamente`) [script].

### 2.7 Condiciones de venta (`/modulos/miCuenta/condicionesVenta.aspx`, solo lo que toca a cobranzas)

Columnas: Nombre, **Cobranza automática**, Visible POS offline, Por defecto. Campos al guardar: nombre, tipo, activa, `cobranzaAutomatica`, `idCaja`, `idBanco`, `formaDePago`, por defecto, visible en POS [script: `condicionesVentas.js`]. Detalle en [01-facturacion.md](01-facturacion.md).

## 3. Entidades y campos

### 3.1 Cobranza (recibo)

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| id | entero | | | |
| cliente (`idPersona`) | FK | sí | | No se cambia al editar (el desplegable queda deshabilitado) [script] |
| tipo | texto | sí | `RC` | El código viejo distinguía RCA/RCB/RCC según condición de IVA; hoy siempre "Recibo" [script: `obtenerComprobantesCobranzasPorCondicion`] |
| fecha | fecha | sí | | Define qué cajas y bancos están activos y la fecha de las retenciones [script] |
| punto de venta | FK | sí | | Numeración propia de recibos por punto de venta [script] |
| número | 8 dígitos | sí | | Sugerido = último + 1; editable [script] [inferido: ¿valida duplicados? Pregunta abierta 11.3] |
| moneda, tipo de cambio | FK, decimal | sí / si moneda ≠ principal | | Todas las formas de cobro van en la moneda del recibo; cajas y bancos de otra moneda se ocultan [script: `actualizarSelectFormaDePago`] |
| observaciones | texto | no | | |
| sobrante a cuenta | bool | | | Se manda en `guardar` solo si el usuario aceptó "dejar el sobrante a cuenta" [script] |
| conciliada | bool, derivado | | | True si se concilió desde Tesorería → Cajas; bloquea la edición [pantalla] [script: `cobroConciliado`] |
| usa saldo a favor | bool, derivado | | | True si el recibo se generó aplicando una cobranza a cuenta; bloquea la edición y oculta Aceptar [pantalla] [script: `saldoAFavor`] |
| usuario alta, usuario modifica | FK | | | Auditoría [pantalla] |
| archivo PDF | texto | | | Generado al guardar (`generarPDF`) en `/files/explorer/<usuario>/comprobantes/<año>/` [script] |

### 3.2 Ítem de cobranza (imputación)

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| comprobante | FK o "Cobranza a cuenta" (`-1`) | sí | Solo comprobantes con saldo del cliente [script] [ayuda] |
| importe | decimal, admite negativo | sí | Negativo para notas de crédito ("Nuevo circuito NC: txtImporte tiene que aceptar valores negativos") [script]. Se sugiere el saldo pendiente convertido a la moneda del recibo |
| saldo | decimal (2 decimales) | | Saldo del comprobante al momento de imputar, se manda al servidor para validar [script] |
| moneda del recibo, moneda principal, tipo de cambio | | | Para convertir [script] |

### 3.3 Forma de cobro

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| forma | lista | sí | Cheque, Débito, Depósito, Efectivo, Transferencia (Nota de crédito solo en recibos viejos) [pantalla] |
| banco | FK | si Débito, Depósito o Transferencia | "Debes ingresar el Nombre del banco" [script] |
| caja | FK | si Efectivo | "Debes ingresar el Nombre de la Caja" [script] |
| cheque | FK a cheque de terceros en cartera | si Cheque | Importe y número se completan desde el cheque y no se editan [script: `changeFormas`, `changeChequeTercero`] |
| nota de crédito + comprobante asociado | FK | si Nota de crédito | "Debes ingresar el comprobante asociado" [script] |
| nro referencia | texto | no | Número de cheque, de operación, etc. |
| importe | decimal > 0 | sí | "El importe debe ser mayor a 0." [script] |
| fecha | fecha | | La del recibo [script] |

### 3.4 Retención sufrida

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| tipo | lista | sí | Ganancias, IIBB, IVA, SUSS, Seg. e Hig, Sellos [pantalla] |
| jurisdicción | FK | si IIBB | "Debes ingresar una juridiccion"; las jurisdicciones salen de Mi cuenta → Configuración impositiva → IIBB [script] [ayuda] |
| nro certificado | texto | sí | "Debes ingresar el tipo de retencion, nro e importe." [script] |
| importe | decimal > 0 | sí | En pesos aunque el recibo sea en dólares; el sistema convierte [ayuda] |
| fecha | fecha | sí en pantalla | El script manda la fecha del recibo, no la del campo [script] [inferido: probable bug; nosotros guardamos la fecha del certificado] |

### 3.5 Cheque de terceros (alta desde la cobranza)

Emisor, banco, número, fecha de emisión, fecha de cobro, fecha de vencimiento, importe (> 0, "El importe debve ser mayor a 0"), observaciones, foto, moneda = la del recibo, propio = no, **estado inicial "Libre"** [script: `cheques.js` → `chequese.aspx/guardar` con `esABM = false`]. Las acciones posteriores (depositar, acreditar, debitar, cobrar por ventanilla, rechazar) son de Tesorería: ver [05-tesoreria-pos.md](05-tesoreria-pos.md).

### 3.6 Aviso de vencimiento (configuración)

| Campo | Tipo | Regla |
|---|---|---|
| tipo | Primer, Segundo, Tercer aviso | Fijos, tres |
| activo | bool | |
| modo | antes / después del vencimiento | |
| días | entero ≥ 0 | |
| asunto, mensaje | texto, HTML | Obligatorios si está activo |

## 4. Flujos y estados

### 4.1 Alta de un recibo

El formulario trabaja contra una **sesión de borrador en el servidor** (`sessionId`): cada "Agregar" de ítem, forma o retención se guarda en esa sesión y recién "Aceptar" (`guardar`) crea el recibo. Cambiar de cliente vacía la sesión (`clearInFo`) [script].

```mermaid
flowchart TD
    A[Nueva cobranza] --> B[Elegir cliente]
    B --> C[Trae pendientes del cliente y próximo Nro de recibo]
    C --> D[Agregar comprobantes: factura, ND suman, NC resta, o Cobranza a cuenta]
    D --> E[Agregar formas de cobro: caja, banco o cheque]
    E --> F[Agregar retenciones con certificado]
    F --> G{Aceptar}
    G -->|formas + retenciones = total| H[Recibo guardado]
    G -->|cobrado > imputado| I[Modal Pago excedido]
    I -->|Sí| J[Recibo guardado + excedente como saldo a favor]
    I -->|No| E
    G -->|cobrado < imputado| K[Error: las formas de cobro deben coincidir]
    K --> E
    H --> L[Genera PDF]
    J --> L
    L --> M{Envío automático de cobranzas activo}
    M -->|sí| N[Manda email con PDF]
    M -->|no| O[Modal: enviar, descargar, imprimir]
```

El caso "cobrado < imputado" es [inferido]: el mensaje del servidor empieza con "Las formas de cobro deben coincidir" y la pantalla abre el modal de pago excedido solo por ese prefijo, así que el mismo error cubre el exceso; si falta plata se supone que el mismo error se muestra sin ofrecer sobrante. Confirmarlo en prueba controlada (pregunta 11.2).

### 4.2 Estados del recibo

```mermaid
stateDiagram-v2
    [*] --> Emitido: Aceptar
    Emitido --> Emitido: editar (ítems, formas, retenciones, fecha, observaciones)
    Emitido --> Conciliado: se concilia la caja o el banco en Tesorería
    Emitido --> Anulado: Eliminar (borra el recibo y libera las facturas)
    Conciliado --> [*]: no se edita
    state "Con saldo a favor" as SAF
    [*] --> SAF: aplicar cobranza a cuenta
    SAF --> [*]: no se edita
```

Eliminar borra el recibo; no hay estado "anulado" visible [script: `cobranzas.aspx/delete`] [inferido: se borra físicamente o lógicamente; nosotros anulamos con contramovimiento].

### 4.3 Estado de una factura según cobranzas

```mermaid
stateDiagram-v2
    [*] --> Pendiente: factura emitida con condición sin cobranza automática
    [*] --> Cobrada: factura con condición de cobranza automática
    Pendiente --> Parcial: recibo por menos del saldo
    Parcial --> Parcial: otro recibo parcial
    Parcial --> Cobrada: saldo = 0
    Pendiente --> Cobrada: recibo por el saldo
    Pendiente --> Vencida: hoy > vencimiento y saldo > 0
    Parcial --> Vencida
    Cobrada --> Parcial: se elimina un recibo
```

"Vencida" y "Por vencer" son los dos estados que muestra Cobranzas pendientes; la factura sale del reporte cuando su saldo llega a 0 [pantalla] [inferido].

### 4.4 Cobranza a cuenta y su aplicación

```mermaid
flowchart LR
    A[Recibo con ítem Cobranza a cuenta $100.000] --> B[Saldo a favor del cliente $100.000]
    C[Factura posterior $80.000] --> D[Aplicar cobranzas a cuenta]
    B --> D
    D --> E[Nuevo recibo con saldo a favor: imputa $80.000 a la factura]
    E --> F[Saldo a favor restante $20.000]
```

Al aplicar, el importe sugerido es el menor entre el saldo a favor y el saldo de la factura; si se escribe más, se aplica el máximo posible; se elige la fecha de imputación [ayuda](https://ayuda.contabilium.com/hc/es/articles/360016549733).

### 4.5 Nota de crédito (nuevo circuito)

- Condición de venta **con** cobranza automática: al emitir la NC se genera sola una cobranza negativa (devolución) que sale de la caja o banco de la condición [ayuda](https://ayuda.contabilium.com/hc/es/articles/36128595829779).
- Condición **sin** cobranza automática: la NC queda en cuenta corriente con saldo pendiente de aplicación; se usa en una cobranza eligiéndola en "Comprobantes a cobrar", donde **resta** del total [ayuda] [script: importe negativo].
- Al compensar una NC contra una factura la cobranza agrega una fila "Devolución de cobranza" [ayuda].

## 5. Reglas de negocio y cálculos

### 5.1 Totales del recibo

```
TOTAL A COBRAR   = Σ importes imputados (facturas y ND positivos, NC negativas, cobranza a cuenta positiva)
SUBTOTAL formas  = Σ importes de formas de cobro
SUBTOTAL ret.    = Σ importes de retenciones
SALDO RESTANTE   = TOTAL A COBRAR − SUBTOTAL formas − SUBTOTAL ret.
```

[pantalla] [script: `obtenerTotales`, `obtenerFormasTotal`, `obtenerRetencionesTotal`, `obtenerSaldo`; las fórmulas exactas las calcula el servidor: inferido por los rótulos]

Para guardar, SALDO RESTANTE debe ser 0, salvo que se acepte dejar el sobrante a cuenta (SALDO RESTANTE < 0).

**Ejemplo 1: dos facturas, una parcial, dos formas y una retención.**

| Concepto | Importe |
|---|---|
| FC A 0003-00000120, saldo $150.000, se imputa todo | 150.000 |
| FC A 0003-00000131, saldo $90.000, se imputa parcial | 50.000 |
| **TOTAL A COBRAR** | **200.000** |
| Transferencia a Banco Galicia | 120.000 |
| Cheque de terceros Nro 4512 | 75.000 |
| **SUBTOTAL formas** | **195.000** |
| Retención IIBB Buenos Aires, certificado 0001-2233 | 5.000 |
| **SALDO RESTANTE** | **0** |

Resultado: la FC 120 queda en saldo 0 (cobrada); la FC 131 queda con saldo 40.000 (parcial). En cuenta corriente el cliente baja 200.000.

**Ejemplo 2: pago excedido.** El cliente transfiere 100.000 para una factura de saldo 92.000. SALDO RESTANTE = 92.000 − 100.000 = −8.000 → modal "Pago excedido". Con "Sí", el recibo imputa 92.000 a la factura y 8.000 quedan como saldo a favor (cobranza a cuenta). Con "No", hay que corregir las formas.

**Ejemplo 3: factura menos nota de crédito.** FC 300.000 y NC (sin cobranza automática) por 50.000 del mismo cliente. Se imputan FC +300.000 y NC −50.000: TOTAL A COBRAR 250.000; se cobra 250.000 en efectivo. Ambas quedan en saldo 0.

### 5.2 Imputación

| Regla | Origen |
|---|---|
| El desplegable lista solo comprobantes del cliente con saldo distinto de 0, más "Cobranza a cuenta" | [script] [ayuda] |
| Al elegir un comprobante se sugiere su saldo completo como importe, convertido a la moneda del recibo | [script: `changeComprobante`] |
| El importe es editable: menor que el saldo = imputación parcial | [ayuda: "Cargar el cobro parcial de una venta"] |
| Se manda el saldo con 2 decimales y el servidor valida que el importe no lo supere | [script] [inferido: no se vio el mensaje del servidor] |
| Al editar un recibo, los comprobantes ya imputados vuelven a ofrecerse con su saldo más lo imputado en ese recibo (`obtenerComprobantesPendientes` recibe `idCobranza`) | [script] [inferido] |
| No hay imputación automática FIFO en el alta manual: el usuario elige cada comprobante. La cobranza masiva y la automática cobran el saldo total de cada factura | [script] [ayuda] |

### 5.3 Formas de cobro

| Forma | Destino obligatorio | Importe | Efecto |
|---|---|---|---|
| Efectivo | Caja (de la moneda del recibo, activa a la fecha) | libre | Ingreso en caja |
| Transferencia, Depósito, Débito | Banco (de la moneda, activo a la fecha) | libre | Ingreso en banco |
| Cheque | Cheque de terceros en cartera o nuevo | fijo = importe del cheque | Cheque pasa a "en cartera" asociado al recibo |
| Nota de crédito (solo recibos viejos) | NC + comprobante asociado | fijo = saldo de la NC | Aplica la NC |

### 5.4 Retenciones sufridas

- Se cargan a mano con el certificado que entrega el cliente; cuentan como cobrado (bajan el SALDO RESTANTE). Ejemplo 1: la retención de 5.000 cancela deuda igual que la plata.
- IIBB exige jurisdicción; las demás no [script].
- "Ganancias e IIBB se calculan de forma automática para AGIP y ARBA" [ayuda]: en la práctica Contabilium sugiere la alícuota según padrón del cliente [inferido: no se vio ningún cálculo en `cobranzas.js`; posiblemente sea en pagos (retenciones que la empresa practica) y la ayuda lo mezcla].
- Se ingresan siempre en pesos aunque el recibo sea en dólares [ayuda].
- Son crédito fiscal de la empresa: alimentan el reporte de retenciones sufridas y la liquidación de IIBB y Ganancias [inferido; ver [07-contabilidad.md](07-contabilidad.md)].

### 5.5 Multimoneda

Monedas: principal (pesos) y secundaria (dólar). Regla de conversión del script, con `TC` = tipo de cambio del recibo [script: `changeComprobante`, `changeChequeTercero`]:

| Moneda del comprobante | Moneda del recibo | Importe sugerido |
|---|---|---|
| igual | igual | saldo |
| dólares | pesos (principal) | saldo × TC |
| pesos | dólares | saldo ÷ TC |

Sin tipo de cambio no se puede elegir un comprobante en otra moneda: "Debe ingresar un tipo de cambio si desea seleccionar un comprobante en otra moneda a la del pago." Cambiar moneda o TC recalcula los ítems y formas ya cargados (`actualizarPreciosPorCambioDeMoneda`) [script].

**Ejemplo 4: factura en dólares cobrada en pesos con diferencia de cambio.** Factura U$S 1.000 emitida con TC 1.000 (= $1.000.000 contables). Se cobra en pesos con TC 1.050: importe sugerido 1.000 × 1.050 = $1.050.000. La factura queda cancelada en su moneda (U$S 0). La diferencia $50.000 es **diferencia de cambio** positiva: en la cuenta corriente vista en pesos (PT) aparece una fila de tipo `DIF` [pantalla: el template trata los tipos RC, PAG y DIF] [inferido: el monto y el asiento de la diferencia no se vieron].

### 5.6 Cuenta corriente: qué suma y qué resta

Visto como cliente (saldo positivo = el cliente nos debe):

| Movimiento | Efecto en el saldo | Columna |
|---|---|---|
| Factura (A, B, C, M, E, FCE) | + total | Importe |
| Nota de débito | + total | Importe |
| Nota de crédito | − total (siempre aparece, aplicada o no) | Importe |
| Recibo (RC): formas de cobro + retenciones | − total del recibo | Importe |
| Recibo de cobranza a cuenta | − total (queda saldo a favor) | Importe |
| Devolución (cobranza negativa por NC con cobranza automática) | + importe devuelto | Importe |
| Diferencia de cambio (DIF) | ± diferencia | Importe |
| Presupuestos, órdenes, remitos | no afectan | |

[ayuda: NC suman/restan y siempre visibles] [pantalla: tipos RC, PAG, DIF] [inferido: signos de devolución y DIF]

`Saldo acumulado(n) = Saldo acumulado(n−1) + importe con signo(n)`, ordenado por fecha de emisión (modo E) o contable (modo C). "Pendiente" es el saldo propio de cada comprobante. Con "ver sólo comprobantes pendientes" se listan solo los de pendiente ≠ 0. Si hay más de 50 movimientos se muestra "Saldo de inicio" = saldo acumulado anterior [pantalla].

**Ejemplo 5: cuenta corriente de un cliente mayorista.**

| Fecha | Tipo | Comprobante | Importe | Pendiente | Saldo acumulado |
|---|---|---|---|---|---|
| 01/11 | FCA | 0003-00000120 | 150.000 | 0 | 150.000 |
| 05/11 | FCA | 0003-00000131 | 90.000 | 40.000 | 240.000 |
| 10/11 | NCA | 0003-00000012 (sin aplicar) | −10.000 | −10.000 | 230.000 |
| 15/11 | RC | 0001-00000045 (150.000 a la 120 y 50.000 a la 131) | −200.000 | | 30.000 |
| 20/11 | RC | 0001-00000046 (cobranza a cuenta) | −50.000 | −50.000 | −20.000 |

Control: la suma de "Pendiente" (0 + 40.000 − 10.000 − 50.000 = −20.000) es igual al saldo final. El cliente tiene 20.000 a favor, pero todavía debe 40.000 de la factura 131: aplicar la NC y la cobranza a cuenta a esa factura la dejaría en 0 y el saldo a favor neto quedaría igual (−20.000). **Invariante: saldo de cuenta corriente = Σ pendientes con signo (facturas y ND positivos, NC y cobranzas a cuenta sin aplicar negativos).** Sirve como test.

### 5.7 Saldos con varias monedas

- **PT**: todo a pesos; los comprobantes en dólares se convierten con el **TC guardado en cada comprobante**, no con el del día [pantalla: nota al pie].
- **DT**: todo a dólares, ídem.
- **PO / DO**: solo comprobantes en esa moneda, en su moneda original.
- El modal de totales muestra el saldo en cada moneda por separado [script: `obtenerSaldoPorMoneda`].

### 5.8 Antigüedad de deuda (Cobranzas pendientes)

Por cada comprobante con saldo > 0: `días = hoy − fecha de vencimiento`.

| Tramo | Condición |
|---|---|
| No vencido (Por cobrar) | días ≤ 0 |
| 1 a 7 | 1 ≤ días ≤ 7 |
| 8 a 15 | 8–15 |
| 16 a 30 | 16–30 |
| 31 a 60 | 31–60 |
| 61 a 90 | 61–90 |
| 91 a 120 | 91–120 |
| 121 o más | ≥ 121 |

Cada celda suma saldos y cuenta comprobantes [pantalla] [inferido: bordes exactos y si usa vencimiento o emisión; el estado Vencida/Por vencer sí usa vencimiento].

**Ejemplo 6** (hoy 09/12): FC vence 20/12 saldo 100.000 → No vencido; FC vence 04/12 saldo 30.000 → 1 a 7 (5 días); FC vence 01/10 saldo 45.000 → 61 a 90 (69 días). Fila: `$100.000 (1) | $30.000 (1) | 0 | 0 | 0 | $45.000 (1) | 0 | 0`.

### 5.9 Cobranza automática por condición de venta

Si la condición de venta de la factura tiene `cobranzaAutomatica = sí`, al emitir la factura se genera solo un recibo por el total con la forma, caja o banco de la condición [script: campos de `condicionesVentas.js`] [ayuda: nuevo flujo NC]. Ejemplo: condición "Contado efectivo" → caja "Local"; factura B $25.000 → recibo RC automático $25.000 en efectivo a caja Local; la cuenta corriente muestra +25.000 y −25.000 (saldo 0).

### 5.10 Avisos de vencimiento

Para cada aviso activo y cada factura con saldo > 0: se envía cuando `hoy = vencimiento − días` (modo antes) o `hoy = vencimiento + días` (modo después) [pantalla] [inferido: la hora y la frecuencia del proceso, y si respeta clientes sin email]. Ejemplo: 1er aviso 3 días antes, 2do 1 día después, 3ro 15 días después; factura vence 10/12 → mails el 07/12, 11/12 y 25/12, salvo que se cobre antes.

### 5.11 Redondeo

Importes a 2 decimales; el saldo se redondea con `Math.round(x × 100) / 100` antes de mandarlo [script].

## 6. Llamadas al servidor

Todas son POST salvo `obtenerFormas` (GET con `sessionId`). No se llamó ninguna.

| Método | Qué hace | Dato que toca |
|---|---|---|
| `cobranzas.aspx/getResults` | Lista recibos (cliente, texto, período, fechas, página) | lectura |
| `cobranzas.aspx/export` | Excel simple o detallado | lectura |
| `cobranzas.aspx/delete` | Elimina un recibo | recibo, saldos, caja/banco, cheques |
| `cobranzase.aspx/obtenerDatos` | Carga un recibo en la sesión para editar | sesión |
| `cobranzase.aspx/clearInFo` | Vacía la sesión de borrador | sesión |
| `cobranzase.aspx/obtenerComprobantesPendientes` | Comprobantes con saldo del cliente (`id`, `idCobranza`) | lectura |
| `cobranzase.aspx/agregarItem`, `eliminarItem`, `obtenerItems` | Imputaciones del borrador (`idComprobante`, `importe`, `saldo`, monedas, TC) | sesión |
| `cobranzase.aspx/obtenerTotales` | TOTAL A COBRAR y en moneda principal | lectura |
| `cobranzase.aspx/agregarForma`, `eliminarForma`, `eliminarFormas`, `EliminarFormaNC`, `obtenerFormas`, `obtenerFormasTotal` | Formas de cobro del borrador (`forma`, `nroRef`, `importe`, `idcheque`, `idBanco`, `idCaja`, `idNotaCredito`, `idComprobanteAsociado`) | sesión |
| `cobranzase.aspx/obtenerFormasDePagoCobranzas` | NC disponibles como forma de cobro (circuito viejo, comentado) | lectura |
| `cobranzase.aspx/agregarRetencion`, `eliminarRetencion`, `obtenerRetenciones`, `obtenerRetencionesTotal` | Retenciones del borrador (`tipo`, `nroRef`, `importe`, `idJuridiccion`, `fecha`) | sesión |
| `cobranzase.aspx/obtenerSaldo` | SALDO RESTANTE | lectura |
| `cobranzase.aspx/actualizarPreciosPorCambioDeMoneda` | Reconvierte el borrador al cambiar moneda o TC | sesión |
| `cobranzase.aspx/guardar` | Crea o actualiza el recibo (`sobranteACuenta`) | recibo, saldos de comprobantes, caja/banco, cheques, retenciones, asiento |
| `cobranzase.aspx/previsualizar` | PDF de vista previa sin guardar | archivo |
| `cobranzase.aspx/generarPDF` | PDF definitivo | archivo |
| `cobranzase.aspx/EnviarCobranzaAutomaticamente` | Email del recibo con el PDF | email |
| `cobranzase.aspx/cobroConciliado`, `saldoAFavor` | Si el recibo está conciliado o viene de saldo a favor (bloqueo) | lectura |
| `cobranzase.aspx/subirImagenes`, `isAbleToEdit` | Adjuntos y permiso de edición | archivo |
| `common.aspx/obtenerUltimoNroRecibo` | Próximo número por tipo y punto de venta | lectura |
| `common.aspx/obtenerChequesCobranzas` | Cheques de terceros disponibles en la moneda | lectura |
| `chequese.aspx/guardar` (desde el modal) | Alta de cheque de terceros, estado Libre | cheque |
| `cheques.aspx/verificarMonedaCheque`, `obtenerChequesSegunAcciones`, `guardarAccion` y demás | Tesorería de cheques | ver doc 05 |
| `common.aspx/getResultsCtaCte`, `getResultsCtaCteSimple` | Cuenta corriente detallada y simple | lectura |
| `common.aspx/obtenerSaldoPorMoneda` | Saldo por moneda con detalle | lectura |
| `common.aspx/ExportarCC`, `ExportarCCSimple`, `ExportarCCPDF`, `ExportarCCSimplePDF` | Exportaciones | archivo |
| `common.aspx/EnviarCC` | Email de cuenta corriente | email |
| `saldosClientes.aspx/getResults`, `export`, `envioMailMasivo` | Saldos por cliente y consulta de pago masiva | lectura, email |
| `cobranzasPendientes.aspx/getResults`, `export`, `exportFactura`, `obtenerCalendario` | Pendientes y tramos | lectura |
| `cobranzasPendientes.aspx/envioMailMasivo` | Consulta de pago masiva | email |
| `cobranzasPendientes.aspx/generarCobranza` | Cobranza masiva | recibos, saldos, caja/banco |
| `avisosVencimiento.aspx/ObtenerAvisosVencimientos`, `guardar` | Configuración de avisos | configuración |
| `common.aspx/tienePermiso` | Chequeo de permiso por página y acción | lectura |

## 7. Permisos

- Cada página tiene un `data-formulario` (`cobranzas`, `cheques`, `cc`, `saldosClientes`, `cobranzasPendientes`) y `common.aspx/tienePermiso(pagina, modulo, accion)` controla las acciones **Create, Edit, Delete** y acciones custom [script: `seguridad/permisos.js`] [pantalla: menú].
- El plan limita módulos: "gestión de pendientes de cobro" aparece como bloqueado en planes menores [pantalla: modal de módulo bloqueado]. Deutsch está en Pro y ve los reportes.
- Recibos conciliados o con saldo a favor no se editan, aunque el usuario tenga permiso [pantalla].
- Detalle de usuarios y permisos en [08-reportes-configuracion.md](08-reportes-configuracion.md).

## 8. Efectos en otros módulos

| Módulo | Efecto al guardar un recibo | Origen |
|---|---|---|
| Facturas | Baja el saldo de cada comprobante imputado; si llega a 0 queda cobrada | [script] [ayuda] |
| Cuenta corriente | Movimiento RC que resta el total del recibo | [pantalla] |
| Cajas | Ingreso por cada forma Efectivo; el recibo puede quedar conciliado desde Tesorería → Cajas y entonces se bloquea | [pantalla] |
| Bancos | Ingreso por Transferencia, Depósito o Débito | [script] |
| Cheques | Alta de cheque de terceros (estado Libre/en cartera) o uso de uno existente; después se deposita, acredita o endosa en un pago | [script] |
| Retenciones | Registro de retención sufrida por tipo y jurisdicción con certificado | [script] |
| Contabilidad | Asiento automático; si no balancea avisa "Cobranza generada correctamente, pero los asientos contables ... no coinciden el Debe y el Haber" y el recibo igual se guarda | [script] |
| Email | Envío automático del recibo si está configurado | [script] |
| Integraciones | La exportación incluye "Integración" e "ID Venta Integración": las ventas de Tiendanube pueden traer su cobranza | [ayuda] [inferido] |
| Stock | Ninguno | |

## 9. Comparación con nuestro sistema

Punto de partida: hoy el sistema registra **pagos de pedidos**, no recibos ni cuenta corriente contable. `Payment` cuelga de un `SalesDocument` (pedido) y "cobrado" es `is_paid`: total ≤ 0, suma de pagos confirmados ≥ total, o Mercado Libre dice `paid` (`apps/sales/payments.py`). La forma `CURRENT_ACCOUNT` solo marca "se cobra después": no existe el saldo deudor del cliente. El saldo a favor sí existe como libro aparte (`CustomerBalance`).

| Funcionalidad de Contabilium | Estado | Dónde / qué hacer |
|---|---|---|
| Pago por pedido, medios, estados (pendiente, confirmado, rechazado, devuelto) | Ya existe | `apps/sales/models.py` (`Payment`), `apps/sales/payments.py` (`is_paid`, `annotate_paid`, `paid_q`) |
| Comprobante de transferencia subido por el cliente y confirmación | Ya existe (mayorista) | `apps/wholesale/payments.py` (`upload_receipt`, `confirm_payment`, `mark_cash_collected`), `PaymentReceipt` en `apps/wholesale/models.py` |
| Cuenta corriente habilitada por cliente | Ya existe (bandera) | `Customer.credit_enabled` (`apps/customers/models.py`), `CustomerAccount.credit_enabled` y `set_credit` (`apps/wholesale/accounts.py`), checkout con `PaymentMethod.ACCOUNT` (`apps/wholesale/checkout.py`) |
| Saldo a favor (libro de altas y usos, se descuenta en el próximo pedido) | Adaptar | `CustomerBalance` en `apps/wholesale/models.py`, `return_balance` en `apps/wholesale/payments.py`. Hay que unificarlo con la cuenta corriente: el saldo a favor es saldo negativo de la misma cuenta, generado por sobrante de cobranza, cobranza a cuenta, NC o faltante |
| Alerta "sin cobrar o sin facturar" | Adaptar | `apps/sales/tasks.py` (excluye cuenta corriente "por definición") y `apps/alerts`. Con cuenta corriente real, la alerta pasa a ser por factura vencida y saldo |
| Reporte "sin cobrar" | Adaptar | `apps/reports/queries.py` (pedidos manuales sin cobrar) → reemplazar por Cobranzas pendientes con tramos |
| Recibo (RC) con número por punto de venta | Nuevo | `apps/sales/numbering.py` usa una secuencia por tipo; agregar `receipt` por punto de venta (o secuencia por PV) |
| Imputación a varios comprobantes, parcial, a cuenta, con NC | Nuevo | Modelo `Receipt` + `ReceiptAllocation(receipt, document, amount)`; saldo de comprobante = total − Σ imputaciones confirmadas |
| Varias formas de cobro con destino caja, banco o cheque | Nuevo (depende de Tesorería, doc 05) | `ReceiptPayment(receipt, method, amount, cash_box/bank_account/cheque, reference)`. Hoy `Payment` no tiene destino |
| Retenciones sufridas con certificado y jurisdicción | Nuevo | `ReceiptWithholding(receipt, kind, jurisdiction, certificate_number, date, amount)` |
| Cheque de terceros alta desde el recibo | Nuevo (doc 05) | Alta mínima desde el recibo; ciclo de vida en Tesorería |
| Facturas, NC, ND como documentos fiscales | Pendiente en doc 01 | `SalesDocument.DocType` ya prevé `INVOICE`, `CREDIT_NOTE`, `DEBIT_NOTE` (marcados "futuro"); falta fecha de vencimiento (hoy iría en `fiscal`) |
| Cuenta corriente con saldo acumulado, modos y monedas | Nuevo | Vista calculada sobre facturas, ND, NC, recibos y diferencias de cambio; no tabla propia |
| Saldos de clientes | Nuevo | Consulta agregada sobre la misma fuente; filtros por fecha hasta y tags (tags no existen en `Customer`) |
| Cobranzas pendientes con tramos y cobro masivo | Nuevo | `apps/reports` como reporte; acción "Cobrar" que abre el recibo precargado |
| Envío por email de recibo, cuenta corriente, consulta de pago y avisos de vencimiento | Adaptar | Infra de mails de `apps/wholesale` (`EmailTemplate`, `OutboundEmail`, `mail.py`, cola con reintentos); hoy es de la tienda mayorista, hay que hacerla general |
| PDF del recibo | Nuevo | Mismo generador que use facturación (doc 01) |
| Cobranza automática por condición de venta | Adaptar | Equivale a lo que hoy hace `is_paid` con pagos de canal (Tiendanube, ML, Mercado Pago): al facturar un pedido ya pagado, generar el recibo automático con destino según medio |
| Bloqueo por conciliación | Nuevo (doc 05) | `Receipt.reconciled_at`; no se edita ni anula si está conciliado |
| Auditoría de alta y modificación | Ya existe | `apps/audit` |
| Permisos por acción | Adaptar | `apps/accounts/roles.py`: agregar `sales.add_receipt`, `sales.void_receipt`, `reports.view_receivables` |
| Multimoneda | Adaptar | `SalesDocument.currency` existe; falta tipo de cambio por documento y la diferencia de cambio. Ver pregunta 11.5 |

## 10. Fuera de alcance y descartes

| Qué | Motivo |
|---|---|
| Borrador del recibo en sesión del servidor (`sessionId`, un método por "Agregar") | Lo resolvemos con un formulario y validación al guardar en una transacción. Menos estado y menos errores |
| Forma de cobro "Nota de crédito" | Contabilium la retiró ("nuevo circuito NC"): la NC se imputa como comprobante negativo. Replicamos solo el circuito nuevo |
| Tipos RCA, RCB, RCC según condición de IVA | Código muerto en Contabilium; el recibo no es comprobante fiscal electrónico. Un solo tipo RC |
| Eliminar recibos | Anular con motivo y conservar el registro (auditoría) en lugar de borrar |
| Guardar el recibo aunque el asiento no balancee | No generamos asientos inconsistentes: si no balancea, no se guarda (o no hay contabilidad, ver doc 07) |
| Cálculo automático de retenciones sufridas por padrón AGIP/ARBA | Las retenciones sufridas las decide el cliente y vienen en su certificado: se cargan a mano. El padrón importa para retenciones que practica la empresa (doc 04) |
| Saldos en dólares con conversión total (DT) | Deutsch factura en pesos; si se confirma que no hay ventas en dólares (11.5), solo pesos |
| Avisos de vencimiento con editor HTML libre | Plantillas de texto con variables, como `EmailTemplate`; menos riesgo de mails rotos |
| Exportación "Detallada" separada | Una sola exportación con una fila por imputación cubre los dos casos |

## 11. Preguntas abiertas

| # | Pregunta | Para | Recomendación |
|---|---|---|---|
| 11.1 | ¿Qué clientes tienen cuenta corriente hoy, con qué plazo (vencimiento de factura) y cuánto deben? ¿Hay saldos iniciales para migrar? | Deutsch | Migrar un saldo inicial por cliente como documento "Saldo inicial" a la fecha de corte, no el historial de comprobantes |
| 11.2 | Si las formas de cobro suman menos que lo imputado, ¿Contabilium rechaza o deja la factura parcial? | Prueba controlada en cuenta de prueba | Rechazar: el usuario baja el importe imputado y queda parcial explícito |
| 11.3 | ¿Contabilium valida número de recibo duplicado por punto de venta? ¿Deutsch usa más de un punto de venta para recibos? | Prueba controlada / Deutsch | Número único por punto de venta, sugerido automático y no editable salvo permiso |
| 11.4 | ¿Reciben retenciones de clientes mayoristas (IIBB, Ganancias, IVA, SUSS)? ¿De qué jurisdicciones? | Contador | Soportar los seis tipos; jurisdicciones de IIBB como tabla (24) |
| 11.5 | ¿Hay ventas o deudas en dólares? | Deutsch | Si no hay, dejar multimoneda fuera de la primera versión con `currency` fija ARS |
| 11.6 | ¿Cheques de terceros: los reciben? ¿Los depositan o los endosan a proveedores? | Deutsch | Alta desde el recibo en la primera versión; ciclo de vida completo con Tesorería |
| 11.7 | ¿El sobrante de una cobranza queda a cuenta o se devuelve? Hoy en mayorista el faltante se decide caso por caso | Deutsch | Preguntar en el recibo (como Contabilium) y que quede en la misma cuenta corriente |
| 11.8 | ¿Usan los avisos de vencimiento o la consulta de pago masiva? ¿Con qué textos y días? | Deutsch | Configurar tres avisos por defecto apagados; activar cuando Deutsch confirme textos |
| 11.9 | Antigüedad de deuda: ¿se cuenta desde el vencimiento o desde la emisión? | Contador | Desde el vencimiento (es lo que usa el estado Vencida/Por vencer) |
| 11.10 | ¿Las ventas de Tiendanube y ML deben aparecer en la cuenta corriente del cliente (factura y recibo automático) o solo las mayoristas y manuales? | Deutsch | Solo clientes identificados (mayoristas y manuales con cliente); consumidor final queda fuera de la cuenta corriente |

## 12. Tickets propuestos

### T1. Recibos de cobranza con imputación (L)

**Alcance.** Modelos `Receipt`, `ReceiptAllocation`, `ReceiptPayment`, `ReceiptWithholding`; numeración por punto de venta; pantalla de alta, edición, anulación y listado con filtros (cliente, fechas, texto) y exportación; cobranza a cuenta y sobrante a cuenta; NC como imputación negativa; saldo de cada comprobante; `is_paid` pasa a considerar imputaciones de recibos además de `Payment`.

**Criterios de aceptación.**
- Recibo con dos facturas (150.000 total y 50.000 parcial de 90.000), transferencia 120.000, cheque 75.000 y retención IIBB 5.000 se guarda; saldos de facturas quedan 0 y 40.000.
- Si formas + retenciones < total imputado, no se guarda y lo dice; si es mayor, ofrece dejar el sobrante a cuenta y, aceptado, el excedente queda como saldo a favor.
- No se puede imputar más que el saldo de un comprobante ni elegir comprobantes de otro cliente.
- NC imputada resta del total; factura 300.000 − NC 50.000 cobradas con 250.000 dejan ambas en 0.
- Efectivo exige caja, transferencia/depósito/débito exigen banco, IIBB exige jurisdicción; importes > 0.
- El número sugerido es el siguiente del punto de venta y no se repite (test de concurrencia).
- Anular un recibo restituye los saldos y queda en auditoría con motivo; uno conciliado no se edita ni anula.
- Test del invariante: saldo de cuenta corriente = Σ pendientes con signo.

**Depende de:** facturas, NC y ND con vencimiento (doc 01); cajas y bancos (doc 05; mientras tanto, lista simple de destinos). **Tamaño:** L.

### T2. Cuenta corriente y saldos de clientes (M)

**Alcance.** Vista de cuenta corriente por cliente (fecha desde/hasta, solo pendientes, saldo de inicio, saldo acumulado), detalle por comprobante con sus imputaciones, Saldos de clientes a una fecha, exportación a Excel y PDF, envío por email. Unifica `CustomerBalance` con la cuenta corriente (migración de movimientos existentes) y lo muestra en "Mi cuenta" de la tienda mayorista.

**Criterios de aceptación.**
- El ejemplo 5 de este documento da saldo final −20.000 y "Pendiente" correcto por fila.
- Saldo de inicio = saldo acumulado al día anterior a "desde".
- Saldos de clientes a fecha X coincide con el saldo final de la cuenta corriente de cada cliente a esa fecha.
- Facturas y ND suman, NC, recibos y retenciones restan; presupuestos y pedidos sin facturar no aparecen.
- El saldo a favor que hoy ve el cliente mayorista sigue siendo el mismo después de la migración.
- Envío por email usa la cola de mails con reintentos y queda registrado.

**Depende de:** T1. **Tamaño:** M.

### T3. Cobranzas pendientes, antigüedad y cobro masivo (M)

**Alcance.** Reporte de comprobantes con saldo > 0 (estado Vencida/Por vencer, filtros cliente, vendedor, fechas, agrupar por cliente), resumen por tramos (no vencido, 1-7, 8-15, 16-30, 31-60, 61-90, 91-120, 121+ días con importe y cantidad), botón Cobrar que abre el recibo precargado, cobranza masiva (fecha, forma, destino, referencia: un recibo por comprobante por su saldo) y consulta de pago masiva por email. Reemplaza la alerta y el reporte "sin cobrar" por "facturas vencidas".

**Criterios de aceptación.**
- Con hoy 09/12, el ejemplo 6 cae en los tramos indicados (bordes 0, 7, 8, 15, 120, 121 cubiertos por tests).
- Total del reporte = Σ saldos de los comprobantes listados = Σ tramos.
- Cobro masivo de 3 facturas genera 3 recibos y deja las 3 en saldo 0; si una falla, no se genera ninguno.
- La alerta diaria lista facturas vencidas con saldo, sin duplicarse (usa `dedupe_key`).

**Depende de:** T1. **Tamaño:** M.

### T4. Comunicaciones de cobranza: recibo PDF, envío automático y avisos de vencimiento (M)

**Alcance.** PDF del recibo; envío del recibo por email (manual y automático configurable); avisos de vencimiento (tres avisos, antes o después, días, asunto y texto con variables: cliente, número, saldo, vencimiento); tarea diaria; generalizar `EmailTemplate`/`OutboundEmail` fuera de la tienda mayorista.

**Criterios de aceptación.**
- Con avisos 3 días antes, 1 y 15 después, una factura que vence el 10/12 genera mails el 07/12, 11/12 y 25/12, y ninguno más si se cobra el 11/12.
- No se manda dos veces el mismo aviso para la misma factura (idempotencia por factura y aviso).
- Clientes sin email quedan listados como "sin envío" en lugar de fallar.
- El PDF muestra comprobantes imputados, formas de cobro, retenciones y total.

**Depende de:** T1 (recibo) y facturas con vencimiento (doc 01). **Tamaño:** M.

### T5. Cobranza automática por condición de venta y multimoneda (M, opcional según 11.5 y 11.10)

**Alcance.** Condición de venta con cobranza automática (forma y destino) que genera el recibo al emitir la factura de un pedido ya pagado (Tiendanube, ML, Mercado Pago, efectivo en local) y la devolución al emitir una NC; tipo de cambio por documento y diferencia de cambio si se confirman ventas en dólares.

**Criterios de aceptación.**
- Factura de pedido pagado por Mercado Pago genera recibo automático con destino "Mercado Pago" y la cuenta corriente queda en 0.
- NC con condición de cobranza automática genera recibo negativo (devolución) en el mismo destino.
- (Si hay dólares) factura U$S 1.000 a TC 1.000 cobrada a TC 1.050 en pesos registra diferencia de cambio de $50.000 y deja la factura en saldo 0.

**Depende de:** T1, doc 01 (facturación) y doc 05 (destinos). **Tamaño:** M.
