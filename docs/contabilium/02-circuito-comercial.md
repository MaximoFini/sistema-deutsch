# 02 · Circuito comercial

Presupuestos, órdenes de venta, remitos personalizados, productos y servicios (con combos y variantes), atributos y campos de producto, listas de precios, clientes y acceso de clientes.

Relevado el 2026-12-09 en la cuenta real de Deutsch (Plan Pro) con el navegador lateral, solo con GET: HTML de las pantallas viejas, sus scripts, las vistas Angular de remitos y el DOM y el bundle de las pantallas React (`/v3/...`). No se guardó, emitió, envió ni eliminó nada. Estado de la cuenta al relevar: 748 productos y servicios cargados (ninguno con variantes), un atributo (`Talle`), catorce rubros, clientes cargados, una sola lista de precios (`Default`), cero presupuestos, cero órdenes de venta manuales y cero remitos. Por eso los listados de presupuestos, órdenes y remitos se vieron vacíos y algunas columnas salen del script, no de datos reales.

La ayuda pública de Contabilium (ayuda.contabilium.com) devolvió 403 a la descarga automática; lo que se cita de ella sale de los fragmentos que muestra el buscador y va marcado **[ayuda]** con el enlace.

## 1. Resumen

- El circuito comercial de Contabilium es: **presupuesto** (cotización con validez) → **orden de venta** (pedido que reserva stock) → **factura** (comprobante con CAE, ver [01-facturacion.md](01-facturacion.md)) → **remito** (documento de entrega, sin precios) → **cobranza** (ver [03-cobranzas-cuenta-corriente.md](03-cobranzas-cuenta-corriente.md)). Cada paso puede saltearse: se factura directo desde un presupuesto o se hace un remito suelto.
- El maestro de **productos y servicios** guarda SKU, rubro, costo, rentabilidad, precio con IVA, alícuota, moneda, stock mínimo y datos contables; los **combos** arman un producto con otros, y las **variantes** cuelgan de un producto padre por atributos (talle).
- Las **listas de precios** son manuales o automáticas (porcentaje sobre el precio base) y se asignan al cliente.
- El **cliente** concentra lo fiscal (documento, condición de IVA, personería, padrón de ARCA) y lo comercial (lista, descuento fijo, plazo de vencimiento, límite de descubierto, vendedor, tags).
- Para Deutsch casi todo esto ya existe en nuestro sistema con otro nombre (catálogo maestro, listas, clientes, `SalesDocument`); lo nuevo de verdad es **presupuesto**, **remito**, **vendedor**, **costo y rentabilidad**, **combos** y algunos campos de cliente.

## 2. Pantallas

### 2.1 Presupuestos · listado `/v3/budgets` (React)

- Para qué: ver y buscar presupuestos emitidos. [pantalla]
- Búsqueda libre: "número de presupuesto o cliente". [pantalla]
- Filtros (modal "Ver filtros"): **Estado** (Todos, Borrador, Enviado, Aprobado, Rechazado, Facturado), **Vendedor** (usuarios adicionales), **Período** (por defecto "Últimos 30 días"), **Fecha de validez hasta**. [pantalla]
- Columnas: Nro, Fecha de validez, Proveedor/Cliente, Vendedor, Estado, Moneda, Total Presup., acciones. [pantalla]
- Acciones: Nuevo presupuesto, Exportar (a Excel; el bundle lo pide con los mismos filtros y `responseType` binario). [pantalla] [script]
- La API interna admite además `condition` (condición de pago), `userRegister` (usuario que lo cargó) y `type`. [script]

### 2.2 Presupuestos · alta `/v3/budgets/addNew` (React) y versión vieja `/presupuestose.aspx`

Tres bloques: [pantalla]

1. **Datos principales**: Proveedor/Cliente (obligatorio; el selector admite clientes y proveedores y en la versión vieja permite crear uno nuevo en un modal), Número (obligatorio; propone el siguiente, `00000001` en una cuenta sin presupuestos).
2. **Datos generales**: Estado (obligatorio, por defecto Borrador), Condiciones de pago (obligatorio, por defecto la primera condición de venta de la cuenta; en Deutsch: Efectivo, Cuenta corriente, MercadoPago, Tarjeta de credito, Pago Nube), Vendedores (opcional), Fecha (hoy) y Fecha de validez (por defecto hoy + 1 mes: 09/12/2026 → 09/01/2027).
3. **Ítems a presupuestar**: Cantidad (por defecto 1), ítem del catálogo (busca desde 2 caracteres) **o** descripción libre, Precio unit. c/IVA, Bonif %, IVA % (por defecto 21). Botón "+ Agregar nuevo item".

Pie: Observaciones, totales (Neto gravado, NO gravado/Exento, IVA, TOTAL), usuario de alta y de modificación, botones **Previsualizar en PDF**, Volver, **Guardar**. [pantalla]

La versión vieja agrega: **Nombre** del presupuesto (obligatorio), **Producto o Servicio** (1 Producto, 2 Servicio, 3 Producto y servicio, se usa para facturar), **Moneda** y **Tipo de cambio**. La etiqueta del precio cambia a "Precio Unit. sin IVA" si la cuenta no trabaja con precios con IVA. [pantalla] [script]

Acciones del presupuesto guardado: [script]

- Descargar PDF (`exportpdf/{id}`; sin id, genera la vista previa con los datos del formulario).
- Enviar por email (Para, separado por comas; Asunto; Mensaje con texto por defecto de la cuenta).
- **Descargar remito** (genera un remito desde el presupuesto).
- Si el estado es **Aprobado**, aparece "Otras acciones": **Crear orden de venta** (guarda y abre `ordenesVentase.aspx?IDPresupuesto={id}`) o **Facturar** (guarda y abre `comprobantese.aspx?IDPresupuesto={id}`).
- Duplicar y eliminar desde el listado.

### 2.3 Órdenes de venta · listado `/modulos/ventas/ordenesVenta.aspx`

- Para qué: pedidos de venta cargados a mano en Contabilium (las ventas de integraciones van por `/modulos/ventas/integraciones.aspx`, ver 2.9). [pantalla]
- Sin órdenes, la pantalla muestra solo "Aún no has creado ninguna orden de venta" y el botón **Crea una orden de venta**. [pantalla]
- Filtros que envía el script: cliente, período, estado, fecha desde/hasta, fecha de vencimiento desde/hasta, número. [script]
- Acciones por fila: editar, duplicar (`?ID={id}&Duplicar=1`), cancelar ("¿Está seguro que desea cancelar la orden nro…?", llama a `delete`), ver en modal, exportar detalle de una orden. [script]
- Exportaciones: simple (`export`) y detallada con ítems (`exportDetallado`). [script]
- **`Ordenes.nuevo()` solo redirige a `ordenesVentase.aspx`** (alta vacía); editar va a `ordenesVentase.aspx?ID={id}`. [script]

### 2.4 Órdenes de venta · alta `/modulos/ventas/ordenesVentase.aspx`

Campos: [pantalla] [script]

- Datos generales: **Comprador/Cliente**\*, **Nro de orden**\* (hasta 10 caracteres), **Depósito**\*, Vendedor.
- Período: **Fecha creación**\*, Fecha vencimiento.
- Moneda: **Moneda**\*, **Tipo de cambio**\* (si es 0: "Debe ingresar un tipo de cambio").
- Ítems: Cantidad\*, ítem o descripción libre, Precio Unit. con IVA\*, Bonif %, IVA %\*. Los ítems admiten **presentación** (unidad de venta con equivalencia, por ejemplo caja de 12). Validaciones: precio > 0 y cantidad > 0. Al cambiar la moneda, recalcula los precios de los ítems.
- Observaciones.
- Al aceptar: total > 0 obligatorio; guarda y ofrece **descargar PDF** de la orden y **enviar por email** al cliente.
- Si viene de un presupuesto (`?IDPresupuesto=`), precarga cliente e ítems. [inferido: confirmar abriendo un presupuesto aprobado en una cuenta de prueba]

### 2.5 Remitos personalizados `/modulos/ventas/remitos.aspx#/remitos` (Angular)

Listado (`/App/Views/Remitos/remitos.html`): [pantalla]

- Filtros: Número Remito/Cliente, Período (Últimos 60, 30, 15, 7 días, Ayer, Hoy, Otro período con fecha desde/hasta).
- Columnas: Nro, Proveedor/Cliente, Fecha remito, acción eliminar.
- Acciones: Nuevo remito, Exportar (Excel), eliminar.

Alta (`remitose.html`): [pantalla] [script]

- **Proveedor/Cliente**\*, **Domicilio**\* (elige entre los domicilios de la persona), **Fecha**\* (hoy), Condición de venta, **Punto de venta**\*, **Número**\* (lo propone el servidor según el punto de venta), Transporte, **Tipo de cambio**\*.
- Ítems: Producto/Servicio **o** descripción libre, Cantidad\*. Columnas: #, Cantidad, Código, Descripción. **No lleva precios.**
- Observaciones (con texto predeterminado de la cuenta).
- Validaciones en orden: cliente, domicilio, punto de venta, fecha, número ≥ 1, al menos un ítem.
- Al guardar: genera el archivo y ofrece Descargar Remito e Imprimir Remito.

### 2.6 Productos y servicios · listado `/conceptos.aspx`

- Filtros: Nombre/Descripción, Tipo (Productos, Servicios, Combos), Código SKU, Estado (Activos, Inactivos), Rubro, Sub rubro, Vista de productos y variantes (todos, solo productos y servicios, con variantes), Atributo y Variante de atributo. [pantalla]
- Columnas: Item (nombre, tipo y código; si es variante, atributos y código del padre), Moneda, Costo Interno s/IVA, Precio Final (con enlace a sus listas de precios y debajo "precio + IVA %"), Stock Tot., Stock Res., Stock Disp. (cada uno abre un modal), acciones. [pantalla]
- Acciones por fila: historial de precios, integraciones donde se usa, editar, duplicar, eliminar (con variantes, elimina padre e hijos). [pantalla]
- Modales: [pantalla] [script]
  - **Historial de precios**: Fecha, Compra, Proveedor, Costo Interno s/IVA, Rentabilidad, Precio c/IVA, Usuario.
  - **Stock**: por depósito, con edición de stock por depósito.
  - **Reservas**: Depósito, Fecha, Nro Orden, Origen, Estado, Cliente, Cantidad total; permite **cancelar la reserva** de una orden de integración pidiendo motivo ("Este proceso es IRREVERSIBLE… aumentará el stock").
  - **Listas de precios**: Lista, Automática, Observaciones, Precio Unit., Precio final.
  - **Integraciones**: Integración, Cuenta, Título, Estado, Tipo de sync.
  - **Detalle del combo**.
- Acciones masivas sobre los tildados: **Actualizar precio** (porcentaje, aumentar o descontar), **Activar/Desactivar**, **Eliminar**. [pantalla] [script]
- Otras: Nuevo producto o servicio, Exportar (simple y detalle de combos), Exportar historial (kardex), Importación masiva de servicios, Actualización masiva de stock, Aumento masivo de precios, **Cambio de moneda** de todos los productos con un tipo de cambio. [pantalla] [script]

### 2.7 Productos y servicios · alta y edición

- **Nuevo** va a `/v3/attributes/addNew` (React): primero se elige **Producto**, **Servicio** o **Combo** ("de 2 o más productos/servicios"). Editar va a `/v3/attributes/edition/{id}`; con variantes, a `/v3/attributes/edition/?cId={padre}&vId={variante}`. [script] [pantalla]
- La edición React tiene tres solapas: [pantalla]
  - **Información principal**: Título\* (contador de 150 caracteres), Rubro\*, Sub-rubro, Estado\*, Descripción, Imagen.
  - **Detalle del precio**: Código (SKU)\*, Código de barras, Alerta de stock mínimo, Costo interno sin IVA, Rentabilidad, Precio unitario con IVA\*, IVA %\*, y muestra el precio sin IVA.
  - **Información adicional**: Marca (y los demás campos de producto activos, ver 2.8), Código OEM, Proveedor origen, Código de proveedor, Visible en módulo ventas (Si/No), Alcanzado por RG 5329/2023 (Si/No), Observaciones.
- La versión vieja `/conceptose.aspx` (se usa para duplicar) suma: Moneda, **Precio automático** (solo combos), **Despachado en Aduana por importación** (tilde), **Productos del combo** (Cantidad + ítem; columnas Cantidad, Código, Descripción, Costo interno s/IVA, Precio unit. sin IVA) y **Cómo mostrar** (Ambos, Combo, Detallado), y las cuentas contables **Cuenta compra**, **Cuenta venta** y **Cuenta mercadería**. [pantalla]

### 2.8 Atributos `/v3/attributes/creation` y campos de producto `/v3/account/productFields`

- Atributos: tabla Nombre del atributo, Variantes del atributo (valores), Estado; buscador, filtro por estado y "Añadir nuevo atributo". Deutsch tiene uno: **Talle**, con valores tipo `32/34`, `34/36`… `46/48`, activo. [pantalla]
- Campos de producto: seis campos descriptivos fijos para todo el catálogo, cada uno con interruptor de activo y "Administrar valores" (hasta 2000 valores): **Marca** (activo, 3 valores), **Línea**, **Material**, **Origen**, **Temporada**, **Calidad** (inactivos, sin valores). "Solo se mostrarán al crear o editar productos los campos que estén activos y tengan al menos un valor activo." [pantalla]

### 2.9 Listas de precios `/modulos/ventas/listaPrecios.aspx`

- Listado: Nombre, Automática (con el porcentaje), Observaciones, Descargar (Excel y PDF de la lista). [pantalla] [script]
- Alta `listaPreciose.aspx`: Nombre\*, Estado\* (Activa, Inactiva), Observaciones, **¿Precios automáticos?** (SI/NO), **Porcentaje**\* si es automática, y opcionalmente **Integración** y **Cuenta** (la lista alimenta el precio de un canal). [pantalla]
- **Modificación de precios por lista** `modifPreciosDeListas.aspx`: grilla de productos con filtros (tipo, estado, rubro, subrubro, SKU, nombre), Precio actual y el precio final en cada lista, editable por producto; consulta también **reglas de descuentos**. [pantalla] [script]
- **Aumento masivo** `aumentoMasivoPrecios.aspx`: filtros por proveedor, rubro, subrubro, SKU (contiene, empieza, termina) y nombre; actualiza **precio unitario** o **costo interno**, **por porcentaje o por monto**, sobre la lista base o sobre una lista **no automática**; tiene previsualización antes de aplicar. También hay importación por CSV de **reglas de precios** (`/importar.aspx?tipo=ReglasPrecios`). [pantalla] [script]

### 2.10 Clientes `/personas.aspx?tipo=c` y `/personase.aspx?tipo=c`

- Listado: búsqueda "Nombre/Código/CUIT/DNI"; columnas Razón Social/Nombre (con nombre de fantasía, documento y teléfono debajo), Código, Ubicación (provincia, ciudad); acciones Agregar cliente, Importación masiva, Exportar, editar y eliminar. [pantalla]
- Alta y edición, tres bloques: [pantalla]
  - **Datos principales**: Tipo de documento\* (DNI, CUIT/CUIL), Número (13), Razón Social/Nombre\* (128), Nombre de Fantasía (128), Código (50), Categoría Impositiva\* (Responsable Inscripto, Consumidor Final, Monotributista, Exento, IVA No alcanzado), Personería\* (Física, Jurídica), Email, Email facturación, botón de **consulta a ARCA** por número de documento, foto.
  - **Domicilio**: País, Provincia (obligatoria al guardar), Ciudad, Domicilio, Piso/Depto, Código Postal, Teléfono, Apodo de Mercado Libre.
  - **Datos complementarios**: Categorías (tags, con alta y edición en modal), **Plazo de venc.** (1, 7, 10, 15, 20, 30, 45, 60 o 90 días), **$ Límite Descubierto**, **% Descuento fijo**, **Lista de precios** (Default y las demás), **Clave Acceso Clientes**, **Vendedor asignado** (usuarios adicionales), Observaciones. El script también envía situación y régimen de Ganancias (para retenciones). [script]

### 2.11 Acceso clientes `/modulos/miCuenta/accesoClientes.aspx`

- Portal externo (`clientes.contabilium.com`) donde el cliente entra con su clave para **descargar sus facturas** y, opcionalmente, **hacer pedidos** y **pagar online con Mercado Pago**. [pantalla]
- Tres tildes: Habilitar acceso, Habilitar pedidos, Habilitar cobro online; más Client ID y Client Secret de Mercado Pago y una URL de notificaciones (IPN) propia de la cuenta. "Válida sólo a partir del plan STANDARD." En Deutsch **los tres están apagados y sin credenciales**. [pantalla]

## 3. Entidades y campos

### 3.1 Presupuesto

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| cliente | FK persona | sí | cliente o proveedor | "El cliente/proveedor es inexistente" si falta [script] |
| número | texto numérico de 8 | sí | siguiente de la cuenta | se pide al servidor (`budgets/lastNumber`) [script] |
| nombre | texto | sí (vieja) | | título libre [pantalla] |
| estado | código | sí | B Borrador, E Enviado, A Aprobado, R Rechazado, F Facturado | ver 4.1 [pantalla] |
| condición de pago | FK condición de venta | sí | las de Mi cuenta | [pantalla] |
| tipo | código | no | 1 Producto, 2 Servicio, 3 Ambos | para facturar [pantalla] |
| vendedor | FK usuario adicional | no | | [pantalla] |
| fecha de emisión | fecha | sí | hoy | [pantalla] |
| fecha de validez | fecha | sí | hoy + 1 mes | [pantalla] |
| moneda, tipo de cambio | FK, decimal | sí | tipo de cambio > 0 | [script] |
| observaciones | texto | no | | [pantalla] |
| ítems | lista | sí | ver 3.3 | total > 0: "El total del presupuesto debe ser mayor a 0" [script] |
| usuario alta / modifica | usuario | auto | | [pantalla] |

### 3.2 Orden de venta

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| cliente | FK persona | sí | [pantalla] |
| nro de orden | texto (10) | sí | [pantalla] |
| depósito | FK depósito | sí | de ahí se reserva [pantalla] [inferido] |
| vendedor | FK usuario adicional | no | [pantalla] |
| fecha creación | fecha | sí | [pantalla] |
| fecha vencimiento | fecha | no | filtro "vencimiento" en el listado [script] |
| moneda, tipo de cambio | | sí | tipo de cambio ≠ 0 [script] |
| ítems | lista | sí | total > 0 [script] |
| estado | código | auto | ver 4.2 [ayuda] [inferido] |
| presupuesto origen | FK | no | `IDPresupuesto` [script] |

### 3.3 Ítem (presupuesto, orden, factura)

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| producto | FK concepto | no | o descripción libre (500) [pantalla] |
| descripción | texto (500) | sí | se copia del producto |
| cantidad | decimal | sí | > 0 [script] |
| precio unitario | decimal | sí | > 0; con o sin IVA según la cuenta [script] |
| bonificación | % | no | [pantalla] |
| alícuota IVA | 0, 2,5, 5, 10,5, 21, 27 | sí | [pantalla] |
| presentación | FK presentación + equivalencia | no | unidad de venta alternativa [script] |

### 3.4 Remito

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| cliente | FK persona | sí | [script] |
| domicilio | FK domicilio de la persona | sí | [script] |
| fecha | fecha | sí | hoy [script] |
| punto de venta | FK punto de venta | sí | [script] |
| número | entero ≥ 1 | sí | sugerido por punto de venta [script] |
| condición de venta | texto | no | [pantalla] |
| transporte | texto | no | [pantalla] |
| tipo de cambio | decimal | sí | [pantalla] |
| observaciones | texto | no | predeterminadas de la cuenta [script] |
| ítems | número, producto o descripción, código, cantidad | ≥ 1 | sin precio [script] |
| origen | comprobante, presupuesto o transferencia | no | ver 4.3 [script] |

### 3.5 Producto o servicio (concepto)

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| tipo | código | sí | P Producto, S Servicio, C Combo | el servicio no tiene stock, stock mínimo, código de barras ni combo [script] |
| código (SKU) | texto (50) | sí | | único [inferido] |
| nombre / título | texto (500; 150 en v3) | sí | | |
| estado | código | sí | A Activo, I Inactivo | |
| rubro | FK | sí | 14 rubros en Deutsch | |
| subrubro | FK | no | depende del rubro | |
| moneda | FK | sí | | se puede cambiar masivamente |
| costo interno s/IVA | decimal | no | | |
| rentabilidad | % | no | | si > 0 el precio se calcula y se bloquea (5.1) |
| precio unitario | decimal | sí | con o sin IVA según la cuenta | |
| IVA % | código | sí | 0, 2,5, 5, 10,5, 21, 27 | |
| precio automático | Si/No | sí (combos) | | el combo toma el precio de sus componentes |
| stock mínimo | decimal | no | | alerta en Mi cuenta |
| despacho de aduana | booleano | no | | producto importado; habilita el reporte "Stock por despacho" |
| código OEM | texto (50) | no | | |
| código de barras | texto (128) | no | | |
| marca, línea, material, origen, temporada, calidad | FK valor | no | | solo si el campo está activo (2.8) |
| proveedor origen | FK proveedor | no | | |
| código de proveedor | texto | no | | |
| cuentas compra, venta, mercadería | FK plan de cuentas | no | | asientos (07) |
| visible en módulo ventas | Si/No | no | | si No, no se ofrece al facturar [inferido] |
| alcanzado por RG 5329/2023 | Si/No | no | | régimen de percepción de IVA de la RG 5329/2023 [ARCA] (texto en [biblioteca.afip.gob.ar](https://biblioteca.afip.gob.ar/)); ver 01 |
| descripción, observaciones, imagen | | no | | |
| combo: componentes | lista (cantidad, ítem) | sí si C | | |
| combo: cómo mostrar | código | no | Ambos, Combo, Detallado | en la factura: solo el combo, solo los componentes o ambos [inferido] |
| variantes | hijos con atributos | no | | cada variante tiene su propio SKU, precio y stock |

### 3.6 Lista de precios

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| nombre | texto | sí | |
| estado | Activa/Inactiva | sí | |
| automática | SI/NO | sí | |
| porcentaje | decimal | si automática | precio = base × (1 + %/100) [inferido] |
| integración y cuenta | FK | no | la lista fija el precio que se publica en ese canal |
| observaciones | texto | no | |
| precios por producto | decimal por concepto | si manual | se editan en "Modificación de precios por lista" |

### 3.7 Cliente (persona tipo c)

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| tipo de documento | código | sí | DNI, CUIT/CUIL | RI y No alcanzado solo CUIT; CF admite DNI o CUIT; persona jurídica solo CUIT [script] |
| número de documento | texto (13) | no | | con él se consulta ARCA |
| razón social / nombre | texto (128) | sí | | |
| nombre de fantasía | texto (128) | no | | ARCA lo completa igual a la razón social |
| código | texto (50) | no | | código interno |
| categoría impositiva | código | sí | RI, CF, MO, EX, NA | define el tipo de factura (01) |
| personería | código | sí | F Física, J Jurídica | |
| email, email de facturación | texto (128) | no | | |
| país, provincia, ciudad, domicilio, piso, CP, teléfono | | provincia sí | país por defecto Argentina | "Debe seleccionar la provincia" [script] |
| apodo de Mercado Libre | texto (50) | no | | une el cliente con compras de ML |
| tags | lista | no | | categorías libres |
| plazo de vencimiento | días | no | 1 a 90 | vencimiento de sus facturas [inferido] |
| límite de descubierto | importe | no | | tope de saldo deudor en cuenta corriente (03) |
| descuento fijo | % (5) | no | | se aplica a sus ítems [inferido] |
| lista de precios | FK | no | Default si no | |
| clave de acceso clientes | texto | no | | portal de clientes |
| vendedor asignado | FK usuario adicional | no | | se propone en sus comprobantes [inferido] |
| situación y régimen de Ganancias | | no | | para retenciones (04) |
| observaciones, foto | | no | | |

## 4. Flujos y estados

### 4.1 Circuito completo

```mermaid
flowchart LR
    P[Presupuesto<br/>Borrador → Enviado → Aprobado] -->|Crear orden de venta| OV[Orden de venta<br/>reserva stock]
    P -->|Facturar| F[Factura<br/>con CAE]
    P -->|Descargar remito| R[Remito]
    OV -->|Facturar| F
    F -->|Generar remito desde comprobante| R
    T[Transferencia entre depósitos] -->|Generar remito| R
    F --> C[Cobranza<br/>ver 03]
    P -. Rechazado .-> X((fin))
    OV -. Cancelada .-> X
```

[script] para las flechas llenas; la conversión orden → factura sale de la ayuda: "Una vez que la orden de venta es facturada, pasa automáticamente al estado Finalizada" ([ayuda](https://ayuda.contabilium.com.uy/hc/es/articles/14927577619859), versión Uruguay).

### 4.2 Estados del presupuesto

```mermaid
stateDiagram-v2
    [*] --> Borrador
    Borrador --> Enviado
    Enviado --> Aprobado
    Enviado --> Rechazado
    Borrador --> Aprobado
    Aprobado --> Facturado: Facturar / Crear OV
    Rechazado --> [*]
    Facturado --> [*]
```

Los cinco estados salen de la pantalla. En Contabilium el estado es un desplegable libre: el usuario puede pasar de cualquiera a cualquiera y el sistema no lo impide [script]. Que enviar por email lo marque Enviado y que facturar lo marque Facturado es [inferido]; se confirma emitiendo en una cuenta de prueba. Las acciones de conversión solo aparecen con estado **Aprobado** [script].

### 4.3 Estados de la orden de venta

No se pudieron ver (cuenta sin órdenes; el desplegable de estado se arma del lado del servidor). Lo que se sabe: [ayuda] [inferido]

```mermaid
stateDiagram-v2
    [*] --> Pendiente: guardar (reserva stock)
    Pendiente --> Finalizada: facturar (consume la reserva)
    Pendiente --> Cancelada: cancelar (libera reserva, definitivo)
    Finalizada --> [*]
    Cancelada --> [*]
```

"Si una orden de venta fue cancelada, ya sea desde el canal de venta o desde Contabilium, no será posible revertir su estado" ([ayuda](https://ayuda.contabilium.com/hc/es/articles/360014645833)). Facturación parcial de una orden: no se vio evidencia [inferido: preguntar].

### 4.4 Orígenes del remito

`GenerarRemitoDesdeComprobante` (factura), `GenerarRemitoDesdePresupuesto` y `GenerarRemitoDesdeTransferencia` (movimiento entre depósitos, ver 06) crean el remito copiando cliente, domicilio e ítems sin precio, y devuelven el PDF [script] [inferido en lo copiado]. El remito no tiene estados: se crea, se edita, se descarga o se elimina [script].

## 5. Reglas de negocio y cálculos

### 5.1 Precio por costo y rentabilidad [script]

Con `f = 1 + IVA/100` (21 % → 1,21):

- Si rentabilidad > 0 y hay costo: `precio_con_iva = (costo + costo × rent/100) × f`; el campo precio queda bloqueado.
- Si rentabilidad > 0 sin costo: la rentabilidad se aplica sobre el precio cargado: `precio_con_iva = precio × f × (1 + rent/100)` (si la cuenta trabaja con precio con IVA, sin multiplicar por f).
- `precio_sin_iva = precio_con_iva / f`.
- **Redondeo** configurable de la cuenta (parámetro `n`; 0 = sin redondeo): `precio_con_iva_redondeado = round(precio_con_iva / n) × n` y el precio sin IVA se recalcula desde ahí.

Ejemplo: costo 10.000, rentabilidad 60 %, IVA 21 %: 10.000 × 1,60 = 16.000 neto; × 1,21 = 19.360 con IVA. Con redondeo a 100: 19.400 con IVA, 16.033,06 neto.

### 5.2 Precio del combo [script] [inferido]

Con "Precio automático = Si" el precio del combo es la suma de `cantidad × precio sin IVA` de los componentes (`actualizarTotalCombo`) y luego se aplica el IVA del combo. Si el costo del combo es 0 se calcula con rentabilidad cero. Ejemplo: 2 × 5.000 + 1 × 3.000 = 13.000 neto → 15.730 con IVA 21 %.

### 5.3 Totales del presupuesto, la orden y la factura [pantalla] [inferido]

Por ítem: `neto = cantidad × precio_sin_iva × (1 − bonif/100)`; `iva = neto × alícuota`. Totales: **Neto gravado** (ítems con IVA > 0), **No gravado/Exento** (IVA 0), **IVA**, **Total**. Con precios cargados con IVA, `precio_sin_iva = precio_con_iva / f`. Redondeo a 2 decimales por ítem (la cantidad de decimales es configurable, `CantidadDecimalesImporte`). Ejemplo: 3 × 12.100 c/IVA con 10 % de bonificación → neto 3 × 10.000 × 0,9 = 27.000; IVA 5.670; total 32.670.

### 5.4 Multimoneda [script]

Presupuesto, orden y remito guardan moneda y tipo de cambio (obligatorio, ≠ 0). Al cambiar la moneda del documento se recalculan los precios de los ítems con el tipo de cambio (`actualizarPreciosPorCambioDeMoneda`). En el maestro, "cambiar moneda" pasa todos los productos a otra moneda con un tipo de cambio dado.

### 5.5 Actualización masiva de precios [script]

`nuevo = actual × (1 + p/100)`; "Descontar" manda `p` negativo. El aumento masivo v2 también acepta un monto fijo y puede tocar costo en vez de precio; sobre listas automáticas no se permite (se recalculan solas).

### 5.6 Lista automática [inferido]

`precio_lista = precio_base × (1 + porcentaje/100)`. Ejemplo: base 10.000, lista mayorista −30 % → 7.000. Confirmar si admite porcentaje negativo y si redondea.

### 5.7 Cliente [script]

- Condición de IVA restringe el tipo de documento (ver 3.7).
- Consulta ARCA: con el número de documento trae razón social y domicilio del padrón; si no encuentra, "No se han encontrado los datos de ARCA". Usa los servicios web de padrón de ARCA [ARCA] ([afip.gob.ar/ws](https://www.afip.gob.ar/ws/)); cuál de los padrones (A5, A13) usa Contabilium no se ve desde el navegador.
- País por defecto: Argentina (id 10); provincia obligatoria.

### 5.8 Validaciones de documentos [script]

Presupuesto: cliente existente, tipo de cambio > 0, total > 0, ítem guardado antes de seguir. Orden: tipo de cambio ≠ 0, total > 0, precio y cantidad > 0. Remito: cliente, domicilio, punto de venta, fecha, número ≥ 1, un ítem.

## 6. Llamadas al servidor

Todas son POST salvo las marcadas; no se llamó ninguna.

| Pantalla | Método | Qué hace | Toca |
|---|---|---|---|
| Presupuestos v3 | `GET budgets` | lista con filtros | presupuestos |
| | `GET budgets/{id}` | lee uno | |
| | `POST budgets` / `PUT budgets/{id}` / `DELETE budgets/{id}` | crea, actualiza, elimina | presupuesto e ítems |
| | `POST budgets/lastNumber` | próximo número | numerador |
| | `POST budgets/export` | Excel del listado | |
| | `POST exportpdf[/{id}][?type=]` | PDF (vista previa o guardado) | |
| | `POST budgets/sendmail` | envía por email (nombre, para, asunto, mensaje) | envío |
| | `GET sale-condition`, `users/additionals`, `currencies`, `rates`, `users/observations` | combos del formulario | |
| Presupuestos viejo | `presupuestose.aspx/guardar`, `agregarItem`, `eliminarItem`, `obtenerItems`, `obtenerTotales`, `previsualizar`, `generarPresupuesto` (PDF), `generarRemito`, `enviarEmail`, `actualizarPreciosPorCambioDeMoneda`; `presupuestos.aspx/getResults`, `delete`, `export`, `ObtenerPresupuesto` | ídem, con ítems en sesión | |
| Órdenes de venta | `ordenesVentase.aspx/guardar` | guarda la orden | orden, reserva de stock |
| | `ordenesVentase.aspx/generarOrden` | genera el PDF | |
| | `ordenesVentase.aspx/enviarEmail` | envía el PDF al cliente | |
| | `ordenesVenta.aspx/getResults`, `delete` (cancela), `export`, `exportDetallado`, `exportDetalle`, `ObtenerOrdenDeVenta` | listado, cancelación, exportes, modal | reserva |
| | `/common.aspx/agregarItemOrdenVenta`, `obtenerItemsOrdenVenta`, `obtenerTotalesOrdenVenta`, `eliminarItem`, `actualizarPreciosPorCambioDeMoneda` | ítems en sesión | |
| Remitos | `GET /api/remitos/TieneDatos`, `ObtenerNumeroRemito?idPuntoDeVenta`, `ObtenerRemito?idRemito` | lectura | |
| | `POST ObtenerRemitos`, `ExportarRemitos` | listado y Excel | |
| | `POST GuardarRemito`, `DELETE EliminarRemito` | alta, edición, baja | remito |
| | `POST GenerarFile?idRemito` | PDF | |
| | `POST GenerarRemitoDesdeComprobante`, `…DesdePresupuesto`, `…DesdeTransferencia` | remito automático | remito |
| Productos | `conceptose.aspx/guardar` | alta y edición (vieja) | concepto, precio, historial |
| | `conceptos.aspx/getResults`, `export`, `exportarKardex`, `getHistorial` | listado y exportes | |
| | `getStock`, `getDisponible`, `getReservas`, `getListaPrecios`, `getIntegraciones`, `ObtenerTablaConInventariosActivos` | modales | |
| | `conceptose.aspx/ModificarStockEnDepositos` | ajusta stock por depósito | stock (06) |
| | `/modulos/ventas/integraciones.aspx/anularOrdenVenta` | cancela reserva de una orden de integración | reserva, stock |
| | `actualizarPreciosMasivo`, `activarDesactivarMasivo`, `eliminarMasivo`, `deleteAll`, `delete`, `EliminarProductoConVariantes`, `cambiarMonedaConceptos` | masivos | conceptos |
| | `/common.aspx/obtenerConceptosCombo`, `actualizarTotalCombo`, `agregarItemCombo`, `eliminarItemsCombo`, `getDetalleCombo` | combos | |
| | `conceptos.aspx/ddlSubRubro`, `ddlAtributo`; `conceptose.aspx/eliminarFoto`, `obtenerDatos`, `obtenerDatosParaCompras` | auxiliares | |
| Listas | `listaPreciose.aspx/guardar`, `guardarPorcentaje`, `ObtenerListaPrecios`, `exportPDF`; `listaPrecios.aspx/getResults`, `delete`, `export`, `exportarLista` | listas | listas |
| | `modifPreciosDeListas.aspx/getResults`, `actualizarPrecio`, `ActualizarPreciosPorProducto`, `obtenerReglasDescuentos` | precios por lista | precios |
| | `aumentoMasivoPrecios.aspx/ObtenerCantidad`, `previsualizar`, `AplicarCambios`; `/common.aspx/obtenerListaPreciosManuales` | aumento masivo | precios o costos |
| Clientes | `personase.aspx/guardar`, `eliminarFoto`, `getTags`, `guardarTags`, `eliminarTags`, `obtenerTagsRefreshed`, `obtenerTagsPersonas`; `personas.aspx/getResults`, `delete`, `export` | ABM | persona |
| | `/common.aspx/ObtenerDatosAfipPersona` | consulta padrón ARCA | |
| | `/common.aspx/obtenerCuitPais` | CUIT genérico de país (clientes del exterior) | |
| | `/personase.aspx/obtenerDatos` | datos del cliente al elegirlo en un documento | |
| Acceso clientes | `accesoClientes.aspx/guardar` | habilita portal, pedidos y cobro | configuración |

## 7. Permisos

- Contabilium controla permisos por **página + módulo + acción** (`Create`, `Edit`, `Delete` y acciones a medida) con una consulta al servidor (`/common.aspx/tienePermiso`) antes de mostrar botones. [script] El detalle por usuario se configura en Mi cuenta → Usuarios (ver [08-reportes-configuracion.md](08-reportes-configuracion.md)).
- Además hay **limitaciones por plan**: crear productos pasa por `manejarLimitaciones("skus", ...)` y el v3 consulta `users/limitations` (tope de SKU según el plan). [script] No aplica a nosotros.
- El portal de clientes requiere plan Standard o superior. [pantalla]

Para nuestro sistema alcanzan permisos de Django por acción, en la línea de los que ya hay en `SalesDocument.Meta.permissions` (`apps/sales/models.py`): crear y editar presupuestos, aprobar o convertir, cancelar órdenes, emitir remitos, **ver costos y rentabilidad** (dato sensible), cambiar precios y listas, y editar datos comerciales del cliente (límite, descuento, lista).

## 8. Efectos en otros módulos

| Acción | Stock | Cuenta corriente | Caja / banco | Contabilidad | Otros |
|---|---|---|---|---|---|
| Guardar presupuesto | no | no | no | no | numerador de presupuestos [script] |
| Guardar orden de venta | **reserva** en el depósito elegido [ayuda] [inferido] | no | no | no | aparece en "Stock Res." y en el modal de reservas |
| Cancelar orden | libera la reserva, definitivo [ayuda] | no | no | no | |
| Facturar orden o presupuesto | descuenta stock (si el producto tiene SKU y el punto de venta mueve stock) [ayuda] | suma deuda si la condición es cuenta corriente (03) | si es contado, cobranza (03) | asiento de venta con las cuentas del producto (07) | orden a Finalizada, presupuesto a Facturado [inferido] |
| Remito | no mueve stock [inferido: confirmar; el remito de transferencia acompaña un movimiento que ya movió stock] | no | no | no | |
| Cambiar costo o precio | no | no | no | no | fila en el historial de precios; listas automáticas se recalculan [inferido] |
| Actualizar stock por depósito desde el producto | ajuste de stock (06) | | | | kardex |
| Cancelar reserva de integración | libera la reserva | | | | la orden del canal queda anulada en Contabilium [script] |
| Producto con lista asociada a integración | | | | | el precio de la lista se publica en el canal [pantalla] |

## 9. Comparación con nuestro sistema

Regla de oro vigente (ver `apps/wholesale/checkout.py`): nada de esto escribe stock ni precios en Tiendanube o Mercado Libre; las reservas son internas.

| Funcionalidad de Contabilium | Estado | Dónde está o dónde iría |
|---|---|---|
| Producto con SKU, nombre, descripción, estado, código de barras, fotos | **Ya existe** | `apps/catalog/models.py` (`Product`, `Variant`): el SKU vive en la variante, que es lo correcto para Deutsch |
| Variantes por atributo (talle, color) | **Ya existe** | `Variant.attributes` (JSON) y `apps/catalog/attributes.py` (orden talle, color). No hay tabla de atributos y valores permitidos: **adaptar** si se quiere validar valores (Contabilium tiene `Talle` con valores fijos) |
| Rubro y subrubro | **Adaptar** | `Product.category` (texto) y `Product.categories` (lista de TN). Falta subrubro y un catálogo controlado de rubros. Propuesta: modelo `Category` con padre en `apps/catalog` |
| Marca y campos descriptivos (línea, material, origen, temporada, calidad) | **Adaptar** | `Product.brand` existe; el resto no hace falta hoy (en Contabilium están apagados) |
| Tipo producto / servicio | **Nuevo, chico** | agregar `Product.kind` (producto, servicio); un servicio no lleva stock. Hoy todo es producto |
| Combos | **Nuevo** | no existe. Modelo `BundleItem` (combo → variante, cantidad) en `apps/catalog`; la venta de un combo reserva y descuenta sus componentes en `apps/inventory/services.py` |
| Costo interno y rentabilidad | **Nuevo** | no hay costo en ningún modelo. Campo `cost` con historial (igual que `PriceListItem`, filas con vigencia) en `apps/pricing`; cálculo 5.1 como servicio |
| Alícuota de IVA por producto | **Adaptar** | hoy la alícuota está en `PriceListItem.vat_rate` y `SalesLine.vat_rate`; conviene que la alícuota sea del producto y la lista la herede |
| Moneda del producto y multimoneda | **Fuera por ahora** | `PriceList.currency` ya permite listas en otra moneda; Deutsch vende en pesos |
| Stock mínimo y alerta | **Adaptar** | no hay campo; `apps/alerts` ya tiene el mecanismo de alertas. Lo cubre el doc 06 |
| Despacho de aduana, RG 5329, código OEM, proveedor origen, cuentas contables | **Nuevo, según 04 y 07** | proveedor origen va con compras (04); cuentas contables con contabilidad (07); aduana y RG 5329 no aplican a Deutsch hoy (pregunta 11.6) |
| Historial de precios | **Ya existe** | `PriceListItem` nunca se pisa (`apps/pricing/services.py::set_price`). Falta la pantalla y el usuario que hizo el cambio (`apps/audit` lo registra) |
| Listas de precios manuales | **Ya existe** | `PriceList` (MINORISTA, MAYORISTA) en `apps/pricing/models.py`; asignación al cliente en `Customer.price_list` |
| Listas automáticas (porcentaje sobre la base) | **Adaptar** | agregar `PriceList.base_list` + `percentage` y que `current_price` calcule al vuelo, o materializar con `set_price` cuando cambia la base |
| Aumento masivo de precios por filtro, porcentaje o monto, con previsualización | **Nuevo** | servicio en `apps/pricing` + pantalla en `apps/catalog/views.py`; previsualizar antes de aplicar como hace `contabilium_import.py` |
| Lista asociada a un canal | **Ya existe en otra forma** | precio por canal en `apps/catalog/channel_view.py` y `ChannelWriteSwitch` |
| Reservas de stock y modal "reservas del producto" | **Ya existe** | `StockLevel.reserved` y `inventory.services.change_reserved` (`apps/inventory`); la tienda mayorista ya reserva al confirmar. Falta la vista por producto de qué pedidos reservan |
| Cliente: documento, condición de IVA, razón social, fantasía, email, teléfono, domicilios | **Ya existe** | `apps/customers/models.py` (`Customer`, `Address`). Falta **IVA No alcanzado** en `VatCondition`, **personería**, **email de facturación** y **código interno** |
| Consulta al padrón de ARCA | **Nuevo** | depende del certificado de ARCA del doc 01; servicio en `apps/customers` |
| Validación tipo de documento según condición de IVA | **Adaptar** | regla 3.7 en el formulario de cliente |
| Lista de precios del cliente | **Ya existe** | `Customer.price_list` |
| Límite de descubierto | **Ya existe** | `Customer.credit_enabled` + `credit_limit`; `CustomerAccount.credit_enabled` en `apps/wholesale/models.py` |
| Descuento fijo del cliente | **Nuevo, chico** | `Customer.discount_percent`, aplicado al armar líneas (`apps/sales/manual.py`, `apps/wholesale/cart.py`) |
| Plazo de vencimiento | **Nuevo, chico** | `Customer.payment_terms_days`; lo usa la cuenta corriente (03) |
| Tags del cliente | **Nuevo, chico** | si se usan (pregunta 11.5) |
| Vendedor asignado y vendedor por documento | **Nuevo** | `Customer.salesperson` y `SalesDocument.salesperson` (FK a usuario); base del reporte de comisiones |
| Apodo de Mercado Libre | **Ya existe en otra forma** | los compradores de ML entran por `ExternalRef` (`apps/integrations`) |
| Presupuesto | **Nuevo** | no existe. Propuesta: `SalesDocument.DocType.QUOTE` + `valid_until`, estados propios y conversión con `related_document` (`apps/sales/models.py`). Reutiliza líneas, totales (`recalculate_totals`) y numeración por tipo (`apps/sales/numbering.py`) |
| Orden de venta | **Ya existe** | es nuestro pedido: `SalesDocument` tipo `order` con estados (`apps/sales/states.py`), pedidos manuales (`apps/sales/manual.py`), pedidos mayoristas (`apps/wholesale/checkout.py`). Falta: depósito elegible, vendedor, fecha de vencimiento y "crear desde presupuesto" |
| Estados de la orden (Pendiente, Finalizada, Cancelada) | **Ya existe, más rico** | `states.py` tiene nuevo, en preparación, listo, despachado, entregado, cancelado, esperando pago, etc. "Finalizada" en Contabilium = facturada; en el nuestro es `invoiced_at` / `invoice_number` |
| Factura desde orden o presupuesto | **Del doc 01** | `DocType.INVOICE` ya previsto; la conversión sigue el mismo patrón que 12.1 |
| Remito | **Nuevo** | no existe documento de entrega. `Shipment` (`apps/sales/models.py`) guarda envío y etiqueta, no un remito numerado. Propuesta: `DocType.DELIVERY_NOTE` con punto de venta y numeración propia, líneas sin precio, PDF |
| Remito desde transferencia entre depósitos | **Depende de 06** | cuando exista `StockMovement.Kind.TRANSFER` con documento |
| PDF de presupuesto, orden y remito | **Adaptar** | ya se genera PDF con reportlab en `apps/fulfillment/pdf.py`; hace falta un formato comercial con marca |
| Envío por email del PDF | **Ya existe el mecanismo** | `OutboundEmail` y `EmailTemplate` en `apps/wholesale/models.py` (cola con reintentos); falta adjunto |
| Exportar listados a Excel | **Adaptar** | hay exportes en `apps/reports`; sumar presupuestos y remitos |
| Presentaciones (caja de 12) | **Fuera por ahora** | Deutsch no vende por presentación (pregunta 11.7) |
| Duplicar documento | **Nuevo, chico** | acción en la ficha |
| Portal de clientes (facturas, pedidos, pago online) | **Ya existe** | es la tienda mayorista: registro y acceso (`apps/wholesale/accounts.py`, `access.py`), pedidos, "Mi cuenta" con historial y facturas (US-6 de `specs/tienda-mayorista`). El cobro con Mercado Pago está fuera de la etapa A |
| Importadores masivos (clientes, combos, reglas de precios) | **Parcial** | existe el importador de productos de Contabilium (`apps/catalog/contabilium_import.py`) |

## 10. Fuera de alcance y descartes

- **Multimoneda en documentos y "cambiar moneda" masivo**: Deutsch vende en pesos. Se deja el campo `currency` que ya existe y no se hace conversión.
- **Presentaciones con equivalencia**: no se vende por caja; si aparece, se resuelve con una variante.
- **Límites por plan** (`manejarLimitaciones`, tope de SKU): son del negocio de Contabilium.
- **Descripción libre en ítems sin producto**: en presupuestos sí conviene (fletes, servicios); en remitos y pedidos que mueven stock no, porque rompe el control de stock.
- **Estado del presupuesto como desplegable libre**: no se copia; nuestras transiciones son explícitas, como en `apps/sales/states.py`.
- **Ítems en sesión del servidor** (`sessionId`, `agregarItem` uno por uno): es un detalle de su arquitectura; nosotros guardamos el documento entero.
- **Campos descriptivos genéricos** (línea, material, origen, temporada, calidad): Deutsch no los usa.
- **Despacho de aduana y RG 5329**: Deutsch no importa directo ni vende alimentos (confirmar en 11.6).
- **Portal externo de Contabilium**: lo reemplaza la tienda mayorista.
- **Cuentas contables por producto**: se deciden en 07; si no hay contabilidad propia, no hace falta.

## 11. Preguntas abiertas

1. **¿Deutsch usa presupuestos hoy?** La cuenta no tiene ninguno. Recomendación: hacerlos igual pero simples (para mayoristas grandes y clubes que piden cotización), sin bloquear el resto del plan.
2. **¿El remito tiene que ser un comprobante con numeración de ARCA (remito R, punto de venta) o alcanza un remito interno numerado?** Recomendación: remito interno "X" con numeración propia por punto de venta; consultar al contador si para el transporte de mercadería a clientes hace falta remito electrónico (COT de ARBA en Provincia de Buenos Aires).
3. **¿Quieren cargar el costo de cada producto en el sistema?** Sin costo no hay rentabilidad ni reporte de margen. Recomendación: sí, con historial, visible solo con permiso.
4. **¿Hay vendedores con comisión?** En la cuenta hay un solo usuario adicional. Recomendación: campo vendedor opcional ahora, reporte de comisiones solo si lo piden.
5. **¿Usan descuentos fijos por cliente, tags o plazos de pago distintos por cliente?** Recomendación: sumar los tres campos (son chicos) y usarlos en la tienda mayorista.
6. **¿Algún producto importado con despacho de aduana o alcanzado por RG 5329?** Recomendación: no implementarlo salvo que el contador diga que sí.
7. **¿Venden combos o kits (por ejemplo, antiparras + gorra)?** Contabilium los soporta, Deutsch no tiene ninguno cargado. Recomendación: dejarlo fuera hasta que haya un caso.
8. **Listas automáticas**: ¿la lista mayorista es un porcentaje fijo sobre la minorista o se fija a mano? Recomendación: si es porcentaje, lista automática con redondeo; si no, dejar las dos manuales como están.
9. **Estados de la orden de venta en Contabilium**: no se pudieron ver (cuenta sin órdenes). Recomendación: no hace falta replicarlos; nuestros estados ya cubren el circuito. Se confirma en una cuenta de prueba solo si se va a migrar historial.
10. **Facturación parcial de un pedido** (entregar y facturar por partes): ¿pasa? Recomendación: no soportarlo en la primera versión; un pedido, una factura.

## 12. Tickets propuestos

### 12.1 Presupuestos (L)

Alcance: nuevo tipo de documento presupuesto en `apps/sales` con cliente, número propio, fecha, validez (por defecto +30 días), condición de pago, vendedor, observaciones y líneas (producto o descripción libre, cantidad, precio, bonificación, IVA). Estados borrador, enviado, aprobado, rechazado, vencido, convertido, con transiciones explícitas. PDF con marca, envío por email con la cola existente, duplicar, listado con filtros (estado, vendedor, período, validez) y exportación. Conversión a pedido (y a factura cuando exista 01).

Criterios de aceptación:
- Crear un presupuesto con dos líneas: los totales (neto, IVA, total) coinciden con 5.3 al centavo.
- Un presupuesto con total 0 o sin cliente no se guarda y muestra el motivo.
- Pasada la fecha de validez, el presupuesto figura como vencido y no se puede convertir.
- Convertir un presupuesto aprobado crea un pedido con las mismas líneas, `related_document` apunta al presupuesto y el presupuesto queda convertido; convertirlo dos veces da error.
- Un presupuesto no reserva ni mueve stock (test).
- El PDF se descarga y el email queda en `OutboundEmail` con el PDF adjunto.

Dependencias: ninguna (la factura llega con 01). Tamaño: **L**.

### 12.2 Remitos (M)

Alcance: documento remito con punto de venta y numeración propia, cliente, domicilio de entrega, transporte, bultos, observaciones y líneas sin precio. Generación desde un pedido (todas las líneas o las pendientes de entregar), desde un presupuesto y, cuando exista, desde una transferencia entre depósitos. PDF imprimible (original y duplicado), listado con filtros y exportación.

Criterios de aceptación:
- Generar un remito desde un pedido copia cliente, domicilio y líneas con cantidades; el número es el siguiente del punto de venta y no se repite (test de concurrencia).
- No se puede guardar sin domicilio ni con cero líneas.
- El remito no mueve stock (test) y se ve desde la ficha del pedido.
- El PDF no muestra precios.

Dependencias: respuesta a la pregunta 11.2. Tamaño: **M**.

### 12.3 Costo, rentabilidad y precios masivos (L)

Alcance: costo interno sin IVA por variante con historial; cálculo de precio por costo + rentabilidad + IVA con redondeo configurable (5.1); listas automáticas por porcentaje sobre una lista base (5.6); aumento masivo por filtros (rubro, SKU, nombre, proveedor) en porcentaje o monto, sobre precio o costo, con previsualización y auditoría; pantalla de historial de precios por variante.

Criterios de aceptación:
- Costo 10.000, rentabilidad 60 %, IVA 21 %, redondeo 100 → precio 19.400 con IVA y 16.033,06 sin IVA.
- Cambiar el precio de la lista base actualiza la lista automática en el mismo momento (test).
- El aumento masivo muestra cuántos productos toca y el antes y después; sin confirmar no escribe nada.
- Cada cambio deja una fila nueva en el historial con usuario y fecha; nunca se pisa una fila.
- El costo solo lo ve quien tiene el permiso.
- Nada de esto escribe precios en Tiendanube ni en Mercado Libre.

Dependencias: pregunta 11.3 y 11.8. Tamaño: **L**.

### 12.4 Ficha comercial y fiscal del cliente (M)

Alcance: completar `Customer` con IVA No alcanzado, personería, email de facturación, código interno, descuento fijo, plazo de vencimiento, vendedor asignado y tags; regla de tipo de documento según condición de IVA; consulta al padrón de ARCA que completa razón social, condición de IVA y domicilio; vendedor en `SalesDocument` y su uso en pedidos y presupuestos; descuento fijo aplicado al armar líneas en pedidos manuales y en la tienda mayorista.

Criterios de aceptación:
- Un cliente Responsable Inscripto no se puede guardar con DNI.
- Consultar un CUIT de prueba completa los datos; un CUIT inexistente muestra "no se encontraron datos" sin romper el formulario.
- Un cliente con 10 % de descuento fijo ve el precio con el descuento en la tienda mayorista y en un pedido manual (test).
- El vendedor asignado se propone al crear un presupuesto o pedido para ese cliente y se puede filtrar por él.

Dependencias: certificado de ARCA del doc 01 para el padrón. Tamaño: **M**.

### 12.5 Rubros, tipo de producto y combos (M, opcional)

Alcance: rubro y subrubro como catálogo controlado (migrando los 14 rubros de Contabilium), tipo producto o servicio (el servicio no tiene stock) y, si 11.7 lo confirma, combos con componentes que reservan y descuentan stock de cada componente.

Criterios de aceptación:
- Los productos importados conservan su rubro y se puede filtrar el catálogo por rubro y subrubro.
- Un servicio se puede vender sin stock y no genera movimientos.
- Vender un combo de 2 × A + 1 × B reserva 2 de A y 1 de B; cancelar el pedido libera las tres unidades (test).

Dependencias: ninguna. Tamaño: **M** (S sin combos).
