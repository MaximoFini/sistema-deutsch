# 04 · Compras y pagos a proveedores

Relevado el 2026-12-09 sobre la cuenta real de Deutsch (Plan Pro), solo con GET de páginas y scripts desde el navegador lateral. La cuenta no tiene compras, órdenes ni pagos cargados, así que lo que sigue sale del HTML, del JavaScript de cada pantalla y de la ayuda pública. No se llamó a ningún método del servidor.

Dato clave de la configuración actual [pantalla]: en `Mi cuenta > Agente de retención` la casilla "Soy agente de retención" está **destildada**, y en `Mi cuenta > IIBB` el tipo de inscripción es **Convenio Multilateral**. Por eso en pagos los combos de régimen de Ganancias aparecen vacíos y en la ficha del proveedor no se ven los campos de retención. Todo lo de retenciones emitidas (sección 5.6 y anexo) **solo aplica si Deutsch es agente de retención**.

## 1. Resumen

- Registra lo que Deutsch le compra a sus proveedores: la factura del proveedor se **carga a mano** (no se emite, no pasa por ARCA), con importes por alícuota de IVA, percepciones y otros impuestos.
- Hay dos formas de cargar una compra: **simple** (solo importes, no toca stock) y **detallada "c/ stock"** (ítems con producto, cantidad y costo, eligiendo depósito: suma stock).
- La **orden de compra** es un documento interno opcional (pedido al proveedor, con estados manuales) que después se vincula a la factura.
- El **pago** cancela uno o varios comprobantes del proveedor con una o varias formas de pago (caja, banco, cheques, nota de crédito) y, si la empresa es agente, con retenciones de Ganancias e IIBB que se calculan solas.
- Reportes: saldo por proveedor (cuenta corriente), cuentas a pagar por vencimiento con pago masivo, pagos realizados e historial de precios de compra por producto.

## 2. Pantallas

### 2.1 Proveedores

| | |
|---|---|
| URL | listado `/personas.aspx?tipo=p`, alta y edición `/personase.aspx?tipo=p` (misma pantalla que clientes, con `tipo=p`) |
| Filtro | texto libre "Nombre/Código/CUIT/DNI" [pantalla] |
| Columnas | Razón social (y nombre de fantasía si difiere), tipo y número de documento, teléfono, código, provincia y ciudad [pantalla] |
| Acciones | Nuevo, editar, eliminar, exportar, importación masiva (`/importar.aspx?tipo=Proveedores`) [pantalla] |
| Alta | Botón "ARCA" que trae los datos fiscales por CUIT (`common.aspx/ObtenerDatosAfipPersona`) [script] |

### 2.2 Órdenes de compra

| | |
|---|---|
| URL | listado `/modulos/compras/ordenesCompras.aspx?tipo=p`, alta `ordenesComprase.aspx?tipo=p` |
| Filtros | proveedor, estado, período (últimos N días u "otro período" con desde/hasta), número [script: parámetros de `getResults`] |
| Acciones | Nueva, editar, duplicar, eliminar, exportar listado, **exportar detalle** de una orden (planilla con los ítems, `exportDetalle`), PDF de la orden (`generarOrden` → `/pdfGenerator.ashx?...&tipoDeArchivo=ordencompra`) [script] |
| Formulario | Proveedor, Nro de orden (obligatorio, hasta 10 dígitos), Área (obligatoria, 50), Solicitante (128), Estado, Fecha, Fecha de entrega, Moneda y tipo de cambio, ítems (cantidad, producto o descripción libre, **costo interno s/IVA**, bonificación %, IVA %), observaciones [pantalla] |
| Columnas de ítems | #, Cantidad, Código, Descripción, Precio unitario sin IVA, Bonif. %, IVA %, Subtotal [pantalla] |

Al guardar se genera el PDF automáticamente y se ofrece descargarlo [script].

### 2.3 Comprobantes de compra

| | |
|---|---|
| URL | listado `/modulos/compras/compras.aspx`; alta simple `comprase.aspx`; alta con stock `compraDetalladase.aspx` |
| Filtros | texto "Nro. de factura/Cliente", período (60, 30, 15, 7 días, ayer, hoy, otro período), proveedor, fecha desde y hasta [pantalla] |
| Columnas | Número (tipo + nro), fecha y leyenda "Operación sujeta a retención" si corresponde, proveedor y documento, Moneda, Imp. neto gravado, IVA, No gravado, Percepciones, Desc. global, Total [pantalla] |
| Acciones | **Nueva compra** (simple), **Nueva compra c/ stock** (detallada), **Importar con IA** (lee la factura de una foto o PDF), exportar, editar, duplicar, eliminar, ver detalle en modal [pantalla, script] |
| Al eliminar | antes consulta `tienePagoUnicoAsociado` (si la compra tiene un pago que la cancela solo a ella, avisa) [script] |

Formulario de compra simple (`comprase.aspx`) por bloques [pantalla]:

1. **Datos generales**: proveedor (o cliente), tipo de comprobante, nro de factura (hasta 13 caracteres), nro de OC (opcional), casilla FCE MiPyME, casilla "Despacho".
2. **Despacho** (solo si el tipo es "Despacho"): código de aduana, fecha de despacho, año, número de despacho, tipo de declaración (Sistema Manual o Sistema María), código de destinación y la tabla de "facturas de exportación" vinculadas (nro de factura, producto, cantidad, quitar).
3. **Período a imputar**: fecha de emisión, fecha contable, 1er y 2do vencimiento.
4. **Moneda**: moneda y tipo de cambio (obligatorio, no puede ser 0).
5. **Importes**: descuento global, gravado al 21, 27, 10,5, 2,5 y 5, no gravado, exento. Si el comprobante no discrimina IVA se ve un único campo "Importe".
6. **Impuestos y percepciones**: IVA, IIBB (abre un modal para cargar el importe **por jurisdicción**), percepción de IVA, impuestos nacionales, municipales, internos, otros, percepción IVA RG 5329/2023.
7. **Totales**: impuestos, importes, total, total en moneda principal y en moneda secundaria.
8. **Datos complementarios**: centros de costo, categoría (con alta y edición en modal), rubro (Bienes, Bienes de uso, Locaciones, Servicios), cuenta contable (si se usa plan de cuentas), foto del comprobante (adjuntar, descargar, eliminar), observaciones, usuario de alta y de modificación.

Formulario con stock (`compraDetalladase.aspx`) [pantalla]: igual, más **Depósito** obligatorio, casilla "NC de despacho" con nro de factura E asociada, y en vez de importes por alícuota una grilla de ítems: cantidad, producto o descripción libre, **costo interno s/IVA**, bonificación %, IVA % (0, 2,5, 5, 10,5, 21, 27), descuentos en cascada o acumulables (D1, D2, D3 y % equivalente), cuenta contable y centro de costo por ítem. Columnas: #, Código, Descripción, Costo interno s/IVA, Bonif. %, IVA %, Cuenta, Centro de costo, Subtotal.

Después de guardar, si el comprobante tiene saldo, aparece el modal "Compra cargada correctamente" que ofrece **registrar el pago** y lleva a `pagose.aspx?IDPersona=..&IDCompra=..&Pago=..` [script].

### 2.4 Pagos a proveedores

| | |
|---|---|
| URL | listado `/modulos/compras/pagos.aspx`, alta `pagose.aspx` |
| Formulario | Proveedor, fecha de pago, nro de pago (hasta 10 dígitos), moneda y tipo de cambio [pantalla] |
| Comprobantes a pagar | combo con los comprobantes pendientes del proveedor (muestra saldo), importe a imputar; tabla: comprobante, importe, importe en moneda del comprobante, total factura, fecha de emisión, fecha de vencimiento [pantalla] |
| Formas de pago | Cheque propio, Cheque de terceros, Débito, Depósito, Efectivo, Transferencia, Nota de crédito; según la forma pide banco, caja, cheque (con alta de cheque en modal), nota de crédito y comprobante asociado; nro de referencia (20) e importe [pantalla] |
| Retenciones | Tipo (Ganancias, IIBB, IVA, SUSS, Seg. e Higiene), régimen, jurisdicción, nro de certificado, alícuota, base de cálculo, código de régimen si no está listado; botones **Calcular régimen general** (IIBB) y **Calcular Ganancias** [pantalla] |
| Al guardar | genera PDF de la orden de pago, modal para enviarlo por mail (para, asunto, mensaje), y si el importe imputado supera lo pagado pregunta "¿Desea dejar el sobrante a cuenta?" [pantalla, script] |
| Al eliminar | consulta `pagos.aspx/existePagoRetencionMes`; si el pago se usó para calcular retenciones del mes advierte que los reportes de retenciones pueden quedar inconsistentes [script] |

### 2.5 Reportes

| Reporte | URL | Filtros | Columnas | Extra |
|---|---|---|---|---|
| Saldos de proveedores | `/modulos/reportes/saldosProveedores.aspx` | proveedor, modo (por fecha de emisión o contable), fecha hasta, moneda, tags | proveedor y tags, documento, saldo, "Ver detalle" | El detalle es la cuenta corriente (últimos 50 movimientos con saldo previo): comprobante, fecha, importe, saldo; pagos con el comprobante aplicado; "Ajuste por TC" (tipo `DIF`). Se puede enviar por mail (`EnviarCC`) [pantalla, script] |
| Cuentas a pagar | `/modulos/reportes/cuentasPagar.aspx` | proveedor, vencimiento (vencidas, vencidas al 1° o 2° vto., próximas a vencer, al 1° o 2° vto.), desde, hasta, moneda; agrupar | estado (Vencida o Por vencer), fecha de emisión, contable, 1° y 2° vto., proveedor, nro de factura, saldo, botón Pagar; totales por tramo: vencido, por pagar, 1-7, 8-15, 16-30, 31-60, 61-90, 91-120, 121+ días | **Pago masivo**: se tildan comprobantes y se genera un pago por cada uno (o por proveedor, ver 11) con fecha, forma (Depósito, Efectivo, Transferencia), caja o banco, referencia y tipo de cambio (`generarPagoMasivo`). También `obtenerCalendario` (vista calendario de vencimientos) [pantalla, script] |
| Pagos a proveedores | `/modulos/reportes/pagoprov.aspx` | proveedor, desde, hasta, moneda | nro de pago, fecha, proveedor, comprobante (o "Pago a cuenta"), fecha de emisión, 1° y 2° vto., imp. gravado, IVA, total abonado, saldo; totales | |
| Historial de compras | `/modulos/reportes/historicoCompras.aspx` | proveedor, producto o variante, desde, hasta | fecha, comprobante, proveedor, documento, código, producto, moneda, precio unitario, IVA, bonificación, cantidad | Sirve para ver la evolución del costo de cada producto |

Reportes impositivos vinculados (fuera de este documento, ver 07 y 08): "Retenciones ARBA 22/25" (`retencionesarba.aspx`), "Agentes de recaudación" (`SicoreRetEmitidas.aspx`, exporte SICORE de retenciones emitidas), "Compras por destino" (`comprasPorProvincias.aspx`), "Compras por cliente".

### 2.6 Mi cuenta: Agente de retención e IIBB

| Pantalla | URL | Campos |
|---|---|---|
| Agente de retención | `/modulos/miCuenta/retenciones.aspx` | una sola casilla "Soy agente de retención" (`esAgenteRetencion`). Hoy: **no** [pantalla] |
| IIBB | `/modulos/miCuenta/iibb.aspx` | IIBB exento, nro de IIBB, tipo de inscripción (Local régimen simplificado, Régimen general, Convenio Multilateral; hoy **Convenio Multilateral**), jurisdicciones donde se aplican percepciones y retenciones, y "transparencia fiscal por jurisdicción" (inscripto sí o no y alícuota, para CABA, Mendoza y Entre Ríos) [pantalla, script] |

## 3. Entidades y campos

### 3.1 Proveedor (comparte tabla con cliente)

| Campo | Tipo | Oblig. | Valores o regla | Origen |
|---|---|---|---|---|
| tipo | texto | sí | `p` proveedor, `c` cliente | [script] |
| tipoDoc | lista | sí | DNI, CUIT/CUIL | [pantalla] |
| nroDoc | texto(13) | sí | validación de CUIT | [pantalla] |
| razonSocial | texto(128) | sí | | [pantalla] |
| nombreFantasia, codigo(50), email, emailFc, telefono(50) | texto | no | | [pantalla] |
| condicionIva | lista | sí | RI, CF, MO, EX, NA (IVA no alcanzado) | [pantalla] |
| personeria | lista | sí | Física, Jurídica | [pantalla] |
| país, provincia, ciudad, domicilio(100), pisoDepto, cp | | no | la **provincia** define si corresponde retener IIBB en esa jurisdicción | [script] |
| saldoInicial | decimal | no | saldo de arranque de la cuenta corriente | [script] |
| tags | lista | no | categorías libres | [pantalla] |
| validez (plazo de vencimiento) | días | no | 1, 7, 10, 15, 20, 30, 45, 60, 90 | [pantalla] |
| limiteDescubierto, porcentajeDesc, descuentoFinanciero | decimal | no | | [script] |
| situacionGanancias | texto | no | vacío = no configurado (no calcula), `EX` = exento de retención; los demás valores serían inscripto y no inscripto | [script]; los códigos de inscripto [inferido: confirmar activando el agente en una cuenta de prueba] |
| regimenGananciasDef | id | no | régimen de Ganancias por defecto al pagarle | [script] |
| exentoRetIIBB, exentoPerIIBB | bool | no | exento de retención y de percepción de IIBB **CABA** | [script] |
| exentoRetIIBBArba, exentoPerIIBBArba | bool | no | ídem **ARBA** | [script] |

### 3.2 Orden de compra

| Campo | Tipo | Oblig. | Valores o regla | Origen |
|---|---|---|---|---|
| idPersona | FK proveedor | sí | | [script] |
| nroOrden | entero(10) | sí | lo carga el usuario | [pantalla] |
| area | texto(50) | sí | | [pantalla] |
| solicitante | texto(128) | no | | [pantalla] |
| estado | lista | sí | Pendiente, Aceptado, Pagado, Conciliado (cambio manual) | [pantalla] |
| fecha | fecha | sí | | [pantalla] |
| fechaEntrega | fecha | no | | [pantalla] |
| idMoneda, tipoDeCambio | | sí | TC distinto de 0 | [script] |
| obs | texto | no | | [pantalla] |
| ítems | lista | al menos uno, total > 0 | ver 3.4 | [script] |

### 3.3 Comprobante de compra

| Campo | Tipo | Oblig. | Valores o regla | Origen |
|---|---|---|---|---|
| idPersona | FK | sí | | [script] |
| tipo | código | sí | ver tabla 5.1 | [script] |
| nroFactura | texto(13) | sí | punto de venta + número | [pantalla] |
| idOrden | FK OC | no | al elegirla trae importe, moneda y TC (`getImporteDeOC`) | [script] |
| idInventario | FK depósito | sí en la detallada | | [pantalla] |
| fceMiPYME | bool | no | visible solo para FC, NC y ND A, B y C | [script] |
| FechaEmision, fecha (contable) | fecha | sí | | [pantalla] |
| fechaPrimerVencimiento, fechaSegundoVencimiento | fecha | no | alimentan Cuentas a pagar | [pantalla] |
| idMoneda, tipoDeCambio | | sí | TC distinto de 0 | [script] |
| importe2, importe5, importe10, importe21, importe27 | decimal | no | neto gravado por alícuota | [script] |
| noGrav, exento | decimal | no | | [script] |
| importeMon | decimal | no | importe total sin discriminar (comprobantes C, B o cuando yo no soy RI); en la detallada es la suma de ítems | [script] |
| descGlobal | decimal | no | resta a los importes | [script] |
| iva | decimal | no | lo calcula la pantalla; editable ±$1 | [script] |
| Jurisdicciones | lista {IDJurisdiccion, importe} | no | percepciones de IIBB; una por jurisdicción, importe > 0 | [script] |
| percepcionIva, percepcionRG5329, impNacional, impMunicipal, impInterno, otros | decimal | no | | [script] |
| idCategoria | FK | no | categorías propias de compras | [script] |
| rubro | lista | no | Bienes, Bienes de uso, Locaciones, Servicios (sirve para el Libro IVA Digital) | [pantalla] |
| idPlanDeCuenta | FK | sí si usa plan de cuentas | se precarga con la última usada para ese proveedor | [script] |
| centros de costo | lista | no | | [pantalla] |
| foto | archivo | no | | [pantalla] |
| obs | texto | no | | [pantalla] |
| facturaConDespacho | bool | no | factura de importación cuyo stock entra por el despacho | [script] |
| codigoAduana(50), fechaDespacho, anio(4), numeroDespacho(50), tipoDeclaracionDespacho (1 Manual, 2 María), codigoDestinacion(50), idDespacho | | sí si tipo = DI | | [script] |
| notaCreditoConDespacho, nroFacturaE | | no | NC sobre una factura E de importación | [script] |
| descuentoFinanciero | decimal | no | | [script] |
| sujetoARetencion | bool | derivado | tipos FCAR, NCAR, NDAR | [pantalla] |

### 3.4 Ítem de OC o de compra detallada

| Campo | Tipo | Regla | Origen |
|---|---|---|---|
| idConcepto o concepto | FK producto o texto(500) | uno de los dos | [pantalla] |
| cantidad | decimal | obligatorio | [pantalla] |
| precio | decimal | **costo interno sin IVA**; al elegir producto se precarga su costo, convertido de moneda si hace falta (`obtenerDatosParaCompras`) | [script] |
| bonif | % | | [pantalla] |
| desc1, desc2, desc3, modalidad | % y A/C | solo compra detallada | [pantalla] |
| iva | % | 0, 2,5, 5, 10,5, 21, 27 | [pantalla] |
| idPlanDeCuenta, centro de costo | FK | solo compra detallada | [pantalla] |

### 3.5 Pago

| Campo | Tipo | Oblig. | Regla | Origen |
|---|---|---|---|---|
| idPersona | FK | sí | | [script] |
| fechaPago | fecha | sí | | [pantalla] |
| nroPago | entero(10) | sí | | [pantalla] |
| idMoneda, tipoDeCambio | | sí | TC distinto de 0 | [script] |
| ítems (imputaciones) | lista {comprobante, importe} | al menos uno o pago a cuenta | importe > 0; si el comprobante es de otra moneda, hace falta TC | [script] |
| formas | lista {forma, nroRef, importe, idBanco, idCaja, idCheque, idNotaCredito, idComprobanteAsociado} | | ver 5.5 | [script] |
| retenciones | lista {tipo, nroCertificado, importe, idJurisdiccion, codRegimen, alicuota, baseCalculo} | no | ver 5.6 | [script] |
| sobranteACuenta | bool | | si lo pagado supera lo imputado | [script] |
| obs | texto | no | | [pantalla] |
| conciliado, saldoAFavorUsado | bool | derivados | bloquean la edición | [script] |

## 4. Flujos y estados

```mermaid
flowchart LR
  OC[Orden de compra<br/>Pendiente] -->|se elige en la factura| FC[Comprobante de compra]
  FC -->|simple| CC[Cuenta corriente proveedor]
  FC -->|c/ stock| ST[Stock +cantidad en depósito]
  FC --> CC
  CC --> PG[Pago]
  PG -->|imputa| FC
  PG -->|forma| CAJ[Caja / Banco / Cheque / NC]
  PG -->|retención emitida| CERT[Certificado de retención]
  PG -->|sobrante| PAC[Pago a cuenta / saldo a favor]
```

Estados de la orden de compra [pantalla]: no hay transiciones automáticas; el usuario elige el estado al editar.

```mermaid
stateDiagram-v2
  [*] --> Pendiente
  Pendiente --> Aceptado
  Aceptado --> Pagado
  Pagado --> Conciliado
```

Estado de un comprobante de compra [inferido de los reportes]: no tiene campo de estado; su situación se deriva del saldo (total menos imputaciones de pagos y NC) y de las fechas de vencimiento: **Por vencer**, **Vencida**, **Pagada** (saldo 0).

Despacho de importación [script]:

```mermaid
flowchart LR
  FE[Factura E del proveedor del exterior<br/>marcada 'Despacho', sin stock] --> DI[Comprobante tipo DI<br/>Despacho de aduana]
  DI -->|Vincular al despacho| ITEMS[Productos y cantidades<br/>de la factura E]
  ITEMS --> ST[Stock entra con el despacho]
```

## 5. Reglas de negocio y cálculos

### 5.1 Tipos de comprobante de compra según condiciones de IVA [script]

| Mi condición | Condición del proveedor | Tipos ofrecidos |
|---|---|---|
| RI | RI, IVA no alcanzado o del exterior | Factura A, A "Op. sujeta a retención" (FCAR), B, E, M; ND A, AR, B, E, M; NC A, AR, B, E, M |
| RI | MO, EX | Factura C, ND C, NC C |
| MO o EX | RI o NA | Factura A, AR, B; ND A, AR, B; NC A, AR, B |
| MO o EX | MO, EX | Factura C, ND C, NC C |
| Siempre | | Ticket (TIC), Cotización (COT), NC de cotización (NCT), 099 - Otros (OTR) |
| Si el proveedor es de ARCA y la empresa usa despachos | | Despacho (DI) |
| RI con proveedor RI/NA/exterior, o MO/EX con proveedor RI/NA | | Liquidación A (LIA), Liquidación B (LIB) |

Al editar, si el original era factura o ND no se ofrecen NC y viceversa.

### 5.2 Cuándo se discrimina IVA [script]

Se muestran los campos por alícuota solo si **yo soy RI** y el tipo es FCA, NCA, NDA, sus variantes "AR", FCM, NCM, NDM, RCA, TIC, OTR o LIA. En cualquier otro caso se carga un único "Importe" (`importeMon`) y se blanquean IVA, gravados, no gravado y exento. Si el tipo es COT o yo no soy RI, MO ni EX, se ocultan impuestos y percepciones.

### 5.3 Totales de la compra simple [script]

```
importes  = Σ gravados (2,5 + 5 + 10,5 + 21 + 27) + no gravado + exento + importeMon − descuento global
iva_calc  = Σ (gravado_i × alícuota_i) − Σ sobre cada alícuota presente de (descGlobal / cantidad_de_alícuotas_con_importe × alícuota_i)
impuestos = IVA + IIBB (suma de jurisdicciones) + percepción IVA + nacionales + municipales + internos + otros + RG 5329
total     = importes + impuestos
```

- El IVA se propone calculado y el usuario puede tocarlo, pero solo **±$1** del cálculo ("El IVA solo puede modificar + o - $1"). Si el cálculo da 0, el IVA cargado debe ser 0.
- El descuento global se reparte **en partes iguales** entre las alícuotas que tienen importe (no proporcional).
- Validaciones: TC distinto de 0, total > 0 ("El importe debe ser mayor a 0"), jurisdicción de IIBB no repetida e importe > 0.

Ejemplo: gravado 21 % $100.000, gravado 10,5 % $50.000, descuento global $10.000.
IVA bruto = 21.000 + 5.250 = 26.250. Descuento por alícuota = 10.000 / 2 = 5.000 → descuento de IVA = 5.000 × 21 % + 5.000 × 10,5 % = 1.050 + 525 = 1.575. IVA = 24.675 (aceptado entre 24.674 y 24.676).
Importes = 150.000 − 10.000 = 140.000. Con percepción IIBB ARBA $3.000 y percepción IVA $4.500: impuestos = 24.675 + 3.000 + 4.500 = 32.175. **Total = 172.175**.

### 5.4 Compra detallada (con stock) [script]

- Subtotal del ítem = cantidad × costo s/IVA × (1 − bonif %) × (1 − descuento equivalente).
- Descuento equivalente: **acumulable** = D1 + D2 + D3; **cascada** = 1 − (1 − D1)(1 − D2)(1 − D3). Ej.: 10 %, 5 %, 2 % → acumulable 17 %, cascada 16,21 %.
- El IVA se calcula por ítem según su alícuota y se suma al total; impuestos y percepciones se cargan como en la simple.
- Multimoneda del costo: si la moneda del producto difiere de la de la compra se convierte con el TC de la compra (multiplica o divide según cuál sea la moneda principal). Cambiar la moneda recalcula todos los ítems (`actualizarPreciosPorCambioDeMoneda`).
- Al guardar se envía `idInventario`: la compra **suma stock** en ese depósito. Si actualiza el costo del producto no se ve en el script (lo hace el servidor) [inferido: ver pregunta 11.2].

### 5.5 Pago: imputación y formas [script]

- Los comprobantes pendientes del proveedor vienen con su saldo, moneda y TC. Si el comprobante está en otra moneda que el pago, el saldo se convierte con el TC del pago (si el pago es en moneda principal se multiplica; si no, se divide). Sin TC: "Si desea ingresar un comprobante en otra moneda, este debe tener una cotización".
- Forma de pago: todas menos Efectivo, Cheque de terceros y Nota de crédito exigen **banco**; Efectivo exige **caja**; Nota de crédito exige **comprobante asociado**; importe > 0.
- Cheque propio: se da de alta en el momento (banco, número, fecha de emisión, de cobro, de vencimiento, importe). Cheque de terceros: se elige de la cartera.
- Nota de crédito como forma de pago: consume una NC del proveedor contra el comprobante asociado (guarda importe neto y bruto de la NC).
- **Cuadre**: total formas + total retenciones = total imputado. Si se imputa de más el servidor responde "Pago excesivo…" y la pantalla ofrece dejar el **sobrante a cuenta**: queda un pago a cuenta (en el reporte figura "Pago a cuenta") que funciona como saldo a favor con el proveedor.
- Un pago **conciliado** con el banco o cuyo **saldo a favor ya se usó** queda bloqueado (no se cambia fecha ni observaciones).
- Ejemplo: factura A $172.175 + ND $10.000 = $182.175 imputados. Retención Ganancias $2.450, transferencia $179.725. Total = 182.175, cuadra.

### 5.6 Retenciones emitidas (solo si Deutsch es agente de retención)

Comportamiento de Contabilium [script]:

**Ganancias** (`calcularAR_Ganancias`, se ejecuta en el servidor):
1. Requiere al menos un comprobante imputado (cuenta también el pago a cuenta).
2. Si el proveedor no tiene "situación de Ganancias" configurada: no calcula y habilita la carga manual. Si está como exento (`EX`): ídem.
3. Envía proveedor, situación (inscripto o no), fecha de pago, régimen elegido (por defecto el del proveedor), TC, moneda y el id del pago (para excluirlo al editar).
4. El servidor aplica la escala o alícuota del régimen sobre lo pagado **en el mes** al proveedor, restando el mínimo no sujeto y las retenciones ya practicadas en el mes, y agrega la retención con su certificado. Por eso al borrar un pago avisa si ese pago entró en el acumulado del mes (`existePagoRetencionMes`). El detalle del algoritmo no está en el script; el anexo A lo describe según la RG 830.
5. El número de certificado manual tiene prefijo del año (`AAAA-` + hasta 11 caracteres).

**IIBB** (`CalcularAR_IIBB`):
1. Solo dos jurisdicciones automáticas: **1 = Buenos Aires (ARBA)** y **2 = CABA (AGIP)**.
2. Si el proveedor está marcado exento en esa jurisdicción, o su domicilio fiscal (provincia) no es esa jurisdicción: no calcula, habilita manual.
3. Consulta el **padrón** (`ConsultarPadronARBA` con régimen "R" de retención, o `ConsultarPadronAGIP`).
4. Si figura con alícuota 0: avisa y no retiene. Si figura con alícuota > 0: retiene esa alícuota sobre la base.
5. Si no figura y es RI con domicilio en esa jurisdicción: usa la **alícuota máxima** del impuesto (`consultarInfoImpuesto` → `AlicuotaMaxRet`). Si no figura y no es RI: no retiene.
6. Base de cálculo (`CalcularAR_IIBB`, servidor): importe neto de IVA de lo pagado [inferido del anexo B; confirmar con el contador].
7. Las retenciones autocalculadas se pueden borrar juntas (`eliminarRetAutoCalculadas`) para recalcular.

**IVA, SUSS, Seg. e Higiene**: solo carga manual (tipo, régimen o código, certificado, base, alícuota, importe).

### 5.7 Orden de compra

- Total = Σ ítems (cantidad × costo s/IVA × (1 − bonif)) + IVA de cada ítem. Debe ser > 0 y el TC distinto de 0 [script].
- **No mueve stock** ni cuenta corriente: es un documento de pedido [inferido: no envía depósito ni hay método de stock; confirmar con la ayuda]. El stock entra con la compra detallada.
- Al vincularla a una factura se traen importe, moneda y TC de la OC (`getImporteDeOC`) [script].

## 6. Llamadas al servidor

| Método | Qué hace | Qué toca |
|---|---|---|
| `personase.aspx/obtenerDatos` | datos del proveedor (condición IVA, exterior, ARCA, provincia, situación Ganancias, régimen por defecto, exenciones) | lectura |
| `personase.aspx/guardar` | alta o edición de proveedor | persona |
| `common.aspx/ObtenerDatosAfipPersona` | datos por CUIT desde ARCA | lectura externa |
| `common.aspx/ObtenerUltimaCuentaContableCliente`, `ObtenerUltimoTipoComprobanteCliente`, `ObtenerUltimoRubroComprobanteCliente`, `ObtenerUltimaCategoriaComprobanteCliente` | precarga lo último usado con ese proveedor | lectura |
| `comprase.aspx/guardar` / `compraDetalladase.aspx/guardar` | guarda la compra (la detallada además los ítems de sesión y el depósito) | compra, cuenta corriente, stock (detallada), asiento |
| `compraDetalladase.aspx/CargarItems`, `common.aspx/agregarItem`, `eliminarItem`, `obtenerItems`, `obtenerTotales` | ítems en sesión de la compra detallada | sesión |
| `common.aspx/changeDiscount`, `compraDetalladase.aspx/changeDescuentosCabecera` | aplica descuentos | sesión |
| `comprase.aspx/getImporteDeOC` | importe#moneda#TC de una OC | lectura |
| `comprase.aspx/getJurisdicciones`, `obtenerJurisdiccionUsuario` | lista de jurisdicciones y la de la empresa | lectura |
| `comprase.aspx/getCategories`, `guardarCategoria`, `eliminarCategoria` | ABM de categorías de compra | categoría |
| `comprase.aspx/ObtenerFacturasSinStockConDespacho` | facturas del proveedor marcadas "despacho" aún sin stock | lectura |
| `agregarProductosDeFacturaADespacho`, `obtenerFacturasSinStockVinculadasDespacho`, `obtenerProductosDeFacturasVinculadasDespacho`, `actualizarCantidadProducto`, `eliminarProductoDespacho`, `eliminarFacturaDeDespacho`, `ObtenerFacturasConDespacho` | arma el despacho con productos de facturas E | despacho, stock |
| `comprase.aspx/eliminarFoto` | quita la foto | archivo |
| `compras.aspx/getResults`, `export`, `delete`, `tienePagoUnicoAsociado` | listado, exporte, baja | compra |
| `ordenesComprase.aspx/guardar`, `generarOrden` | guarda la OC y genera su PDF | OC |
| `common.aspx/obtenerItemsOrdenCompra`, `agregarItemOrdenCompra`, `eliminarItemOrdenCompra`, `obtenerTotalesOrdenCompra`, `actualizarPreciosPorCambioDeMoneda` | ítems de la OC en sesión | sesión |
| `conceptose.aspx/obtenerDatosParaCompras` | costo y moneda del producto | lectura |
| `ordenesCompras.aspx/getResults`, `export`, `exportDetalle`, `delete` | listado, exportes, baja | OC |
| `pagose.aspx/obtenerComprasPendientes` | comprobantes con saldo del proveedor | lectura |
| `pagose.aspx/agregarItem`, `eliminarItem`, `obtenerItems`, `obtenerTotales`, `ObtenerComprobantesDeSession` | imputaciones en sesión | sesión |
| `pagose.aspx/agregarForma`, `eliminarForma`, `eliminarFormas`, `EliminarFormaNC`, `obtenerFormas`, `obtenerFormasTotal`, `obtenerFormasDeCobroPagos` | formas de pago en sesión | sesión |
| `pagose.aspx/agregarRetencion`, `eliminarRetencion`, `obtenerRetenciones`, `eliminarRetAutoCalculadas` | retenciones en sesión | sesión |
| `pagose.aspx/calcularAR_Ganancias` | calcula y agrega la retención de Ganancias | sesión |
| `common.aspx/ConsultarPadronARBA`, `ConsultarPadronAGIP`, `consultarInfoImpuesto`, `pagose.aspx/CalcularAR_IIBB` | padrón, alícuota máxima y cálculo de IIBB | lectura externa, sesión |
| `pagose.aspx/obtenerCanItemsNoPagoACuenta` | cuántas imputaciones no son a cuenta | lectura |
| `pagose.aspx/guardar` | guarda el pago (con `sobranteACuenta`) | pago, cuenta corriente, caja, banco, cheques, retenciones, asiento |
| `pagose.aspx/generarPago`, `previsualizar` | PDF de la orden de pago | archivo |
| `pagose.aspx/EnviarPagoAutomaticamente` | manda el PDF por mail al proveedor | mail |
| `pagose.aspx/pagoConciliado`, `saldoAFavor` | dicen si el pago está bloqueado | lectura |
| `pagos.aspx/getResults`, `export`, `delete`, `existePagoRetencionMes` | listado y baja | pago |
| `cuentasPagar.aspx/getResults`, `export`, `obtenerCalendario`, `generarPagoMasivo` | reporte y pago masivo | pagos |
| `saldosProveedores.aspx/getResults`, `export`, `common.aspx/getResultsCtaCte`, `getResultsCtaCteSimple`, `EnviarCC` | saldos y cuenta corriente | lectura, mail |
| `pagoprov.aspx/getResults`, `export`; `historicoCompras.aspx/getResults`, `export` | reportes | lectura |
| `/modulos/miCuenta/retenciones.aspx/guardar` (`esAgenteRetencion`), `iibb.aspx/guardar` (jurisdicciones, nro, exento, tipo, inscripto CABA, alícuota) | configuración impositiva | empresa |

## 7. Permisos

[script] Los permisos de Contabilium son por página y módulo con tres acciones: **Create**, **Edit**, **Delete** (`common.aspx/tienePermiso`, `permisos.js`). Los scripts de compras no los consultan en el navegador; el control está en el servidor y en el menú. Además el plan limita cantidad de comprobantes (`ObtenerLimitacionesPorModulo`, "Límite de comprobantes") y el módulo de contabilidad está bloqueado en el plan de Deutsch.

Para nuestro sistema alcanza con permisos de Django por modelo (`add`, `change`, `delete`, `view`) sobre proveedor, orden de compra, compra y pago, más uno específico para **anular pagos con retenciones** y otro para **configuración impositiva**.

## 8. Efectos en otros módulos

| Operación | Stock | Costo de producto | Cuenta corriente proveedor | Caja y banco | Cheques | Contabilidad | Impuestos |
|---|---|---|---|---|---|---|---|
| Orden de compra | no | no | no | no | no | no | no |
| Compra simple | no | no | **debe** (aumenta deuda; NC al revés) | no | no | asiento compra (si hay plan) | Libro IVA Compras, percepciones sufridas por jurisdicción |
| Compra c/ stock | **+cantidad en depósito** | probablemente sí [inferido] | debe | no | no | ídem | ídem |
| Despacho DI | +stock de los productos de las facturas E vinculadas | | debe (tributos de aduana) | no | no | ídem | IVA importación |
| Pago | no | no | **haber** (baja deuda) | egreso por caja o banco | cheque propio emitido o de terceros entregado | asiento pago | retenciones emitidas (SICORE, ARBA, AGIP) |
| Pago a cuenta | no | no | saldo a favor | egreso | | | |
| Pago masivo | no | no | haber por cada comprobante | egreso | no | | no calcula retenciones [inferido] |

## 9. Comparación con nuestro sistema

Hoy el sistema no tiene compras, proveedores ni pagos. Lo que existe y se puede reutilizar:

| Funcionalidad | Estado | Dónde | Comentario |
|---|---|---|---|
| Proveedor | **Nuevo** | crear `apps/purchasing/` (o `apps/suppliers/`) | `apps/customers/models.py` (`Customer`) ya tiene tipo y número de documento y condición de IVA; conviene copiar sus choices a un modelo `Supplier` propio en vez de mezclar con clientes como Contabilium. Reusar `Address` si se generaliza, o un domicilio fiscal simple con provincia (la provincia es necesaria para IIBB) |
| Orden de compra | **Nuevo** | `apps/purchasing/` | documento + líneas sobre `apps/catalog` `Variant`; no mueve stock |
| Comprobante de compra simple | **Nuevo** | `apps/purchasing/` | importes por alícuota, percepciones por jurisdicción, vencimientos |
| Comprobante con stock | **Nuevo, usa lo existente** | `apps/inventory/models.py` | `StockMovement.Kind.PURCHASE` ya existe marcado "futuro (F-04)"; `StockLevel` y `Warehouse` alcanzan. Falta un servicio `receive_purchase()` en `apps/inventory/services.py` (hoy solo hay `apply_sync_level` y `change_reserved`) que cree el movimiento con `reference_type`/`reference_id` apuntando a la línea de compra y actualice `on_hand` |
| Costo del producto | **Nuevo** | `apps/catalog/models.py` | `Variant` no tiene costo. Agregar `cost` (s/IVA), `cost_currency` y `cost_updated_at`, o una tabla de historial de costos alimentada por las compras (equivale al reporte Historial de compras) |
| Fuente de verdad del stock | **Adaptar** | `apps/core/sources.py` (`DataSource`) | mientras Contabilium siga siendo dueño del stock, una compra cargada acá no debe mover stock o hay doble conteo; el servicio debe consultar `DataSource` antes de escribir |
| Pago a proveedor | **Nuevo** | `apps/purchasing/` | `apps/sales/models.py` `Payment` es cobro de ventas (medio y estado); no sirve para pagos con imputación múltiple. Modelo propio: pago, imputaciones, formas, retenciones |
| Caja, banco, cheques | **Depende de 05** | ver [05-tesoreria-pos.md](05-tesoreria-pos.md) | las formas de pago necesitan cuentas de caja y banco y cartera de cheques; hasta que existan, guardar la forma y una referencia de texto |
| Cuenta corriente de proveedor | **Nuevo** | `apps/purchasing/` | se deriva de compras, NC, ND y pagos; mismo enfoque que la cuenta corriente de clientes de [03-cobranzas-cuenta-corriente.md](03-cobranzas-cuenta-corriente.md) |
| Reportes | **Adaptar** | `apps/reports/` (`queries.py`, `excel.py`, `filters.py`) | saldos, cuentas a pagar con tramos de vencimiento, pagos e historial de compras salen con las utilidades de exporte a Excel existentes |
| Auditoría | **Ya existe** | `apps/audit/` | registrar alta, edición y anulación de compras y pagos |
| Asientos contables | **Depende de 07** | | Deutsch no usa contabilidad en Contabilium (bloqueada por plan); se puede dejar para después |
| Retenciones emitidas | **Nuevo, condicional** | `apps/purchasing/withholding.py` | solo si Deutsch pasa a ser agente; ver anexos |

## 10. Fuera de alcance y descartes

| Qué hace Contabilium | Decisión | Motivo |
|---|---|---|
| Proveedores y clientes en la misma tabla | No replicar | En Contabilium un proveedor puede ser cliente; para Deutsch son mundos distintos y mezclarlos ensucia la cartera de clientes |
| Dos pantallas de compra (simple y "c/ stock") | Unificar en una con líneas opcionales | Una compra con líneas de producto mueve stock; una sin líneas (servicios, alquiler, fletes) solo importes. Menos confusión |
| Ítems guardados en sesión del servidor antes de guardar | No replicar | Es un artefacto de su arquitectura; en Django se guarda el formulario completo en una transacción |
| IVA editable ±$1 | Replicar como tolerancia configurable | Las facturas de proveedores redondean distinto; sirve |
| Descuento global repartido en partes iguales entre alícuotas | **No replicar** | Es incorrecto cuando las bases difieren: repartir proporcional a cada base gravada |
| Despacho de aduana (DI, Sistema María, facturas E sin stock) | Fuera de alcance salvo que Deutsch importe directo | Pregunta 11.4 |
| Importar con IA, foto del comprobante | Solo adjunto PDF o foto; la IA queda para después | Útil pero no imprescindible |
| Tipos de comprobante COT, NCT, TIC, LIA, LIB, FCAR, M | Reducir a A, B, C, E y "Otro" con sus NC y ND | Deutsch es RI y compra a RI y monotributistas; M y "sujeta a retención" son raros |
| Rubro, categoría, cuenta contable y centro de costo | Solo **rubro** (para Libro IVA) y **categoría** de gasto | Contabilidad no se usa |
| Estados de OC manuales (Pagado, Conciliado) | Reemplazar por estados derivados | Pendiente → Recibida parcial → Recibida, según lo facturado o ingresado |
| Retenciones IVA, SUSS, Seguridad e Higiene | Fuera de alcance | Deutsch no es agente; si lo fuera, primero Ganancias e IIBB |
| Envío automático por mail del pago | Después | Bajo valor inicial |
| Calendario de vencimientos | Después | La tabla por tramos alcanza |

## 11. Preguntas abiertas

| # | Pregunta | Para | Recomendación |
|---|---|---|---|
| 11.1 | ¿Deutsch es o será **agente de retención** de Ganancias o de IIBB (ARBA o AGIP)? En Contabilium está destildado | Contador | Si la respuesta es no, sacar retenciones del primer entregable y dejar solo carga manual de retenciones (tipo, certificado, importe) |
| 11.2 | ¿La compra con stock actualiza el **costo del producto** en Contabilium? ¿Con qué criterio: último costo o promedio ponderado? | Probar en una cuenta de prueba o soporte de Contabilium | Usar **último costo** s/IVA en moneda de la compra convertido a pesos, y guardar historial; el promedio ponderado solo si el contador lo pide para valuar inventario |
| 11.3 | ¿Quién carga las compras y con qué detalle? ¿Las de mercadería se cargan con productos o solo con importes? | Deutsch | Mercadería con líneas (mueve stock cuando nuestro sistema sea dueño del stock); servicios y gastos solo con importes |
| 11.4 | ¿Deutsch importa directamente (despachos de aduana) o compra a importadores locales? | Deutsch | Si no importa, descartar despachos |
| 11.5 | ¿Usan órdenes de compra hoy? ¿Recepción parcial? | Deutsch | Implementar OC simple con recepción contra la compra; si no la usan, dejarla para después |
| 11.6 | ¿Pagan en dólares a algún proveedor? | Deutsch | Soportar moneda y TC en compra y pago desde el inicio (el modelo de ventas ya tiene moneda) |
| 11.7 | ¿El pago masivo genera un pago por comprobante o uno por proveedor? No se ve en el script | Probar en cuenta de prueba | Implementar uno por proveedor, imputando todos sus comprobantes tildados |
| 11.8 | ¿Cuál es la base de la retención de IIBB: neto de IVA o total? | Contador | Neto de IVA (ver anexo B) |
| 11.9 | Mientras Contabilium siga facturando y siendo dueño del stock, ¿las compras se cargan en los dos sistemas? | Deutsch y nosotros | Cargar en uno solo; durante la transición, nuestro sistema registra la compra sin mover stock (fuente de verdad en `DataSource`) |

## 12. Tickets propuestos

### T1. Proveedores y comprobantes de compra (L)

Alcance: modelo `Supplier` (documento, razón social, condición de IVA, provincia, plazo de pago, email, tags, saldo inicial), ABM con consulta de padrón ARCA opcional; modelo de compra con tipo (FC, NC, ND A, B, C, E, Otro), número, fechas de emisión, contable y dos vencimientos, moneda y TC, importes por alícuota, no gravado, exento, descuento global, IVA, percepciones de IVA, IIBB por jurisdicción, RG 5329, impuestos nacionales, municipales e internos, otros, rubro, categoría, adjunto, observaciones; listado con filtros y exporte a Excel.

Criterios de aceptación:
- Con gravado 21 % $100.000, gravado 10,5 % $50.000 y descuento global $10.000 repartido **proporcional**, el IVA propuesto es 21.000 + 5.250 − (6.666,67 × 21 % + 3.333,33 × 10,5 %) = 26.250 − (1.400 + 350) = 24.500,00; el usuario puede corregirlo hasta ±$1 y no más.
- No se puede guardar sin proveedor, tipo, número, fechas obligatorias, TC > 0 y total > 0.
- No se puede cargar dos veces el mismo tipo + número para el mismo proveedor.
- Si el proveedor es monotributista solo se ofrecen comprobantes C y no se discrimina IVA.
- Percepción IIBB: no se repite jurisdicción y el importe es > 0.
- El listado muestra neto gravado, IVA, no gravado, percepciones, descuento y total, y exporta a Excel.

Dependencias: ninguna. Tamaño: **L**.

### T2. Compras con productos, stock y costo (M)

Alcance: líneas de compra (variante o descripción libre, cantidad, costo s/IVA, bonificación, IVA %); depósito; servicio `receive_purchase()` en `apps/inventory/services.py` que crea `StockMovement` kind `purchase` y actualiza `StockLevel`, respetando `DataSource`; costo en `Variant` con historial; NC de compra con líneas resta stock; reporte "Historial de compras".

Criterios de aceptación:
- Una compra de 10 unidades de la variante X en el depósito por defecto deja un movimiento `purchase` de +10 con referencia a la línea y `on_hand_after` correcto.
- Si `DataSource` dice que el stock lo maneja Contabilium, la compra se guarda pero no crea movimiento, y la pantalla lo avisa.
- Anular la compra crea el movimiento inverso (no borra el original).
- El costo de X queda en el último costo s/IVA convertido a pesos con el TC de la compra (ej.: USD 12 × TC 1.000 = $12.000) y el historial muestra fecha, proveedor, comprobante y costo.
- Descuentos en cascada 10 %, 5 %, 2 % dan 16,21 % equivalente.

Dependencias: T1. Tamaño: **M**.

### T3. Pagos a proveedores y cuenta corriente (L)

Alcance: pago con imputación a uno o varios comprobantes (incluidas NC como forma de pago), formas Efectivo, Transferencia, Depósito, Débito, Cheque propio, Cheque de terceros (con referencia; caja, banco y cheques se enlazan cuando exista 05), retenciones cargadas a mano (tipo, jurisdicción, régimen, certificado, base, alícuota, importe), pago a cuenta y sobrante a cuenta, multimoneda; PDF de orden de pago; cuenta corriente y reportes Saldos de proveedores, Cuentas a pagar (tramos 1-7, 8-15, 16-30, 31-60, 61-90, 91-120, 121+ y vencido) con pago masivo por proveedor, y Pagos a proveedores.

Criterios de aceptación:
- No se puede guardar si formas + retenciones ≠ imputado, salvo que el usuario acepte dejar el sobrante a cuenta; el sobrante aparece como "Pago a cuenta" y se puede imputar después.
- Un comprobante en USD por USD 1.000 pagado en pesos con TC 1.050 muestra saldo $1.050.000; el pago exige TC.
- El saldo del proveedor a una fecha = saldo inicial + compras y ND − NC − pagos, por fecha de emisión o contable, y coincide entre el reporte de saldos y el detalle de cuenta corriente.
- Cuentas a pagar ubica cada comprobante en el tramo correcto según su primer o segundo vencimiento respecto de hoy.
- Pago masivo: tildar 3 comprobantes de 2 proveedores genera 2 pagos, cada uno imputando los suyos.
- Anular un pago devuelve el saldo a los comprobantes y queda en auditoría.

Dependencias: T1; integración con caja y banco según 05. Tamaño: **L**.

### T4. Órdenes de compra (M)

Alcance: OC con número correlativo, área, solicitante, fecha, fecha de entrega, moneda, líneas con costo s/IVA; estados derivados (Pendiente, Recibida parcial, Recibida, Cancelada); PDF y exporte del detalle; vínculo con la compra que trae las líneas pendientes.

Criterios de aceptación:
- La OC no mueve stock ni cuenta corriente.
- Al crear una compra desde la OC se precargan proveedor, moneda, TC y líneas con cantidades pendientes; recibir 6 de 10 deja la OC en "Recibida parcial" con 4 pendientes.
- PDF con datos de Deutsch, proveedor, líneas y totales; exporte a Excel del detalle.

Dependencias: T1, T2. Tamaño: **M**.

### T5. Retenciones automáticas de Ganancias e IIBB (XL, condicional)

Solo si la pregunta 11.1 confirma que Deutsch es agente. Alcance: configuración de agente por impuesto; en el proveedor situación de Ganancias (inscripto, no inscripto, exento), régimen por defecto, exenciones de retención IIBB por jurisdicción; tabla de regímenes de la RG 830 con alícuotas, mínimos y escala versionados por vigencia; cálculo según anexo A con acumulado mensual; padrones ARBA y AGIP importados mensualmente y cálculo según anexo B; numeración de certificados, PDF del certificado; exportes SICORE/SIRE (Ganancias), ARBA y ARCIBA.

Criterios de aceptación:
- Reproduce los ejemplos A.4 y B.3 de este documento al centavo.
- Un segundo pago en el mismo mes al mismo proveedor y régimen retiene sobre el acumulado menos lo ya retenido; anular el primero avisa que afecta retenciones del mes.
- Retención menor al mínimo (Ganancias $240) no se practica.
- Proveedor exento o sin configurar: no calcula y permite carga manual.
- Cambiar la tabla de montos con una fecha de vigencia no altera retenciones anteriores.

Dependencias: T3. Tamaño: **XL**.

## Anexo A. Retención de Ganancias (RG 830) — solo si Deutsch es agente de retención

### A.1 Normativa [ARCA]

- Texto actualizado de la RG 830 (AFIP/ARCA), con sus anexos: <https://biblioteca.afip.gob.ar/dcp/REAG01000830_2000_04_26>. El Anexo VIII vigente figura como "texto según RG 5740 (ARCA)" (julio 2025, solo cambió los códigos 112 y 113 de seguros de retiro).
- Página de ARCA sobre retenciones de Ganancias: <https://www.afip.gob.ar/gananciasYBienes/ganancias/retenciones/>.
- RG 5423/2023 (nuevo código 119 para profesiones liberales y oficios, con escala propia y mínimo no sujeto $160.000 desde el 1/10/2023): resumen en <https://contadoresenred.com/regimen-de-retencion-ganancias-para-el-ejercicio-de-profesiones-liberales-u-oficios-actualizacion-rg-5423-2023/amp/>.
- RG 5822/2026 modificó la RG 830 en febrero de 2026, pero sobre intereses en moneda extranjera, no sobre los mínimos.
- Hay reclamos públicos (julio de 2026) porque los mínimos siguen desactualizados: <https://www.iprofesional.com/impuestos/462582-contadores-reclaman-ante-la-manifiesta-desactualizacion-de-la-rg-830-de-arca>. **Antes de implementar, el contador tiene que confirmar la tabla vigente**; por eso el modelo guarda los montos con fecha de vigencia y no en el código.

### A.2 Algoritmo [ARCA, arts. 25, 26 y 29 de la RG 830]

Para cada pago, por proveedor y por régimen (concepto):

```
acumulado_mes   = Σ importes netos de IVA pagados al proveedor en el mes calendario por ese régimen (incluye este pago y los anteriores, aunque ya hayan sufrido retención)
base            = acumulado_mes − monto_no_sujeto    (los no inscriptos no restan mínimo en varios regímenes)
si base <= 0    → no retiene
retencion_total = base × alícuota   (o escala, si el régimen va "según escala")
retencion       = retencion_total − retenciones ya practicadas en el mes por ese régimen
si retencion < mínimo de retención (art. 29: $240; $1.020 alquileres urbanos a no inscriptos) → no retiene
```

- La base es el importe **sin IVA** (el IVA discriminado no integra la base). Pagos parciales: se toma la parte neta proporcional del comprobante pagado.
- Moneda extranjera: se convierte a pesos al tipo de cambio de la fecha de pago.
- Esto explica en Contabilium `existePagoRetencionMes`: borrar un pago cambia el acumulado de los pagos posteriores del mismo mes.

### A.3 Regímenes más probables para Deutsch [ARCA; montos según RG 4525/2019 y RG 5423/2023, a confirmar]

| Código | Concepto | Inscripto | No inscripto | Monto no sujeto mensual |
|---|---|---|---|---|
| 78 | Enajenación de bienes muebles y bienes de cambio (mercadería) | 2 % | 10 % | $224.000 |
| 94 | Locaciones de obra y servicios (fletes no de carga, diseño, mantenimiento) | 2 % | 28 % | $67.170 |
| 95 | Transporte de carga | 0,25 % | 28 % | $67.170 |
| 31 / 32 | Alquileres de inmuebles urbanos / rurales | 6 % | 28 % | $11.200 |
| 25 | Comisiones | según escala | 28 % | $16.830 |
| 119 | Profesiones liberales y oficios | según escala del código 119 | 28 % | $160.000 |

Escala general del Anexo VIII (RG 4525/2019) para los regímenes "según escala" [ARCA, a confirmar contra el anexo vigente]:

| Más de $ | A $ | Fijo $ | Más % | Sobre excedente de $ |
|---|---|---|---|---|
| 0 | 8.000 | 0 | 5 | 0 |
| 8.000 | 16.000 | 400 | 9 | 8.000 |
| 16.000 | 24.000 | 1.120 | 12 | 16.000 |
| 24.000 | 32.000 | 2.080 | 15 | 24.000 |
| 32.000 | 48.000 | 3.280 | 19 | 32.000 |
| 48.000 | 64.000 | 6.320 | 23 | 48.000 |
| 64.000 | 96.000 | 10.000 | 27 | 64.000 |
| 96.000 | en adelante | 18.640 | 31 | 96.000 |

La escala del código 119 tiene la misma forma con tramos más altos (primer tramo hasta $71.000 al 5 %; el segundo, hasta $142.000, $3.550 + 9 % sobre el excedente de $71.000) [ayuda externa, a confirmar].

### A.4 Ejemplo (montos inventados, régimen 78, proveedor inscripto)

- 5/3: pago de una factura con neto $180.000 (+ IVA). Acumulado $180.000 < $224.000 → no retiene.
- 20/3: pago de otra factura con neto $300.000. Acumulado = 480.000. Base = 480.000 − 224.000 = 256.000. Retención total = 256.000 × 2 % = 5.120. Retenciones previas del mes = 0 → **retiene $5.120**, que se descuenta del importe a transferir y se emite el certificado.
- 28/3: pago con neto $50.000. Acumulado 530.000, base 306.000, total 6.120, menos 5.120 ya retenido = $1.000 ≥ $240 → **retiene $1.000**.
- Si en ese último pago el neto fuera $10.000: total 5.320 − 5.120 = $200 < $240 → no retiene (queda para el próximo pago del mes).

## Anexo B. Retención de IIBB (ARBA y AGIP) — solo si Deutsch es agente de retención

Deutsch está en Convenio Multilateral [pantalla]. Ser agente de recaudación de IIBB lo designa cada fisco (por nómina o por superar montos de ingresos); no es opcional ni se elige en el sistema.

### B.1 ARBA (provincia de Buenos Aires) [normativa provincial]

- Norma: Disposición Normativa Serie "B" 1/2004 y modificatorias (régimen general de retención, arts. 320 y siguientes): <https://normas.gba.gob.ar/ar-b/disposicion/2004/1/204103>. Últimos cambios sobre quiénes son agentes: RN 7/2026 <https://www.arba.gov.ar/archivos/Tramites/RN%207-2026.pdf>.
- **Padrón de alícuotas** por CUIT, publicado mensualmente por ARBA para los agentes (archivo descargable con usuario de agente); la alícuota de retención la fija ARBA para cada contribuyente según su riesgo fiscal.
- Cálculo: `retención = base × alícuota del padrón`, con base = importe del pago **neto de IVA** (y de otros impuestos) cuando el proveedor es RI con IVA discriminado; si no está en el padrón y corresponde retener, se aplica la alícuota máxima del régimen (es lo que hace Contabilium con `AlicuotaMaxRet`).
- Solo se retiene a proveedores con jurisdicción Buenos Aires (domicilio o sujetos a la provincia en CM) y hay un monto mínimo de operación y de retención fijado en la norma [a confirmar el valor vigente con el contador].
- Declaración: quincenal o mensual por el aplicativo/servicio web de Agentes de Recaudación (ARBA - SIRCAR para CM).

### B.2 AGIP (CABA)

- Norma vigente: Resolución 296/AGIP/2019 y modificatorias (reemplazó a la 939/2013 desde el 1/1/2020): <https://boletinoficial.buenosaires.gob.ar/normativaba/norma/496314>. Anexo: <https://documentosboletinoficial.buenosaires.gob.ar/publico/PE-RES-MEFGC-AGIP-296-19-ANX.pdf>.
- **Padrón de regímenes generales** (alícuotas por CUIT, mensual) y padrón de alto riesgo fiscal; si el proveedor no figura, se usa la alícuota general del anexo según actividad (Contabilium: si no figura y es RI con domicilio en CABA, alícuota máxima; si no es RI, no retiene).
- Cálculo igual que ARBA: base neta de IVA × alícuota; exportes por ARCIBA (SIRCAR en CM).

### B.3 Ejemplo (inventado)

Pago a un proveedor RI con domicilio en provincia de Buenos Aires por una factura de $121.000 (neto $100.000 + IVA $21.000). El padrón ARBA del mes le asigna 1,75 %.
Retención = 100.000 × 1,75 % = **$1.750**. Se transfiere 121.000 − 1.750 = $119.250 y se emite el certificado. Si el padrón dijera 0,00 %, no se retiene (Contabilium lo avisa así).

### B.4 Qué hace falta para implementarlo

| Dato | Fuente | Frecuencia |
|---|---|---|
| Ser agente y nro de agente | contador | una vez |
| Padrón ARBA de retenciones | descarga en el sitio de ARBA con clave de agente | mensual |
| Padrón AGIP | descarga en el sitio de AGIP | mensual |
| Alícuotas máximas y mínimos | norma vigente | cuando cambie |
| Jurisdicción del proveedor | ficha del proveedor | al alta |
