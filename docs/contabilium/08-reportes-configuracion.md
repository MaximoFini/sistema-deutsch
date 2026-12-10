# 08 · Reportes y configuración

Relevado el 2026-12-09 sobre la cuenta real (Plan Pro, vacía) desde el navegador lateral, solo con GET de páginas y scripts. No se apretó Guardar, Exportar ni Buscar con efectos; los métodos de servidor (POST) no se llamaron, así que las fórmulas de cada columna salen del nombre de los campos que devuelve el servidor, de los textos de ayuda de cada pantalla y de la ayuda pública. Lo que no se pudo confirmar va como [inferido].

La ayuda pública (ayuda.contabilium.com) devolvió 403 a la descarga automática, así que no hay citas [ayuda] en este documento. Para abrir el panel "Personalizar" del dashboard se hizo un clic y se salió sin guardar.

Aviso para quien siga relevando: `datosGenerales.aspx/eliminarFoto` es un **GET que borra el logo**. No pedirlo nunca.

## 1. Resumen

- Contabilium tiene ~45 reportes viejos (un `.aspx` cada uno, mismo molde: filtros, tabla, Excel) y un dashboard v3 con 9 widgets que se eligen por usuario.
- De los 32 reportes del alcance, para Deutsch valen unos 12: stock valorizado, kardex, reservas, rentabilidad, ranking, ventas por canal, cuenta corriente y saldos, cuentas a pagar, turnos del local, liquidez. El resto se fusiona o se descarta (sección 2 y 10).
- Nuestro M7 ya cubre ventas por canal, ranking, agotados y operación con datos mejores que los de Contabilium (neto de ML, talle y color). Falta todo lo que necesita **costo**, **compras**, **cuenta corriente** y **tesorería**, que llegan con los otros módulos.
- Usuarios: Contabilium tiene 4 niveles y 113 casillas de permiso por pantalla y por acción, más widgets y restricción por empresa, punto de venta, caja y depósito. Nuestro sistema tiene roles + permisos puntuales por usuario: el modelo alcanza; hay que sumar los permisos nuevos, la restricción por depósito/caja y comisión y descuento máximo.
- Configuración de empresa (razón social, CUIT, condición de IVA, logo, domicilio fiscal) y parámetros (decimales, redondeo, vender sin stock, precio con IVA, actualizar costo desde compras) no existen en nuestro sistema y son prerequisito de facturación.

## 2. Pantallas

### 2.1 Patrón común de los reportes [script]

Todos los reportes viejos (`/modulos/reportes/x.aspx`) siguen el mismo molde:

- Un formulario de filtros arriba, botón **Buscar** que llama `x.aspx/getResults` (POST, JSON con los filtros más `page` y `pageSize`) y pinta el resultado con una plantilla jQuery (`resultTemplate`), más una fila de totales (`resultTemplateTotales`) cuando corresponde.
- Botón **Exportar** que llama `x.aspx/export` con los mismos filtros (sin paginar); el servidor arma un Excel y devuelve el nombre del archivo, que aparece como enlace **Descargar**. Los que tienen detalle tienen además `exportDetalle`.
- Validación en cliente: "La fecha desde es mayor a la fecha hasta".
- Los que tienen filtro **Moneda** reciben `idMoneda`; con multimoneda muestran totales en moneda principal y secundaria (`TotalGeneral` / `TotalGeneralMonedaSec`).
- Muchos tienen un enlace **Ver detalle** por fila que abre un modal con `getDetail` / `GetResultsDetalle` (los comprobantes que componen esa fila).
- Calcula todo el servidor: el script no hace cuentas, solo formatea (`ToMoneyFormat`).

En el menú, Reportes se divide en Financieros y Económicos, Impositivos, Productos y Gestión [pantalla]. También existe **Stock por despacho** (`chkFuncionalidades_4_161`), que no estaba en la consigna.

**Impositivos (fuera de este documento):** IVA Ventas (`iva-ventas.aspx`), IVA Compras (`iva-compras.aspx`), Posición IVA (`IvaPosicion.aspx`), Retenciones (`retenciones.aspx`), Retenciones ARBA 22/25 (`retencionesarba.aspx`), Percepciones (`percepciones.aspx`), Libro IVA Digital / CITI (`citiVentas.aspx`), IVA Simple (`ivaSimple.aspx`), Agentes de recaudación / SICORE (`SicoreRetEmitidas.aspx`), CM SifereWeb (`CM-SifereWeb.aspx`). Ver 01-facturacion y 04-compras-pagos.

Contexto para las recomendaciones: Deutsch vende indumentaria deportiva, ~77 % de los pedidos por Mercado Libre, el resto Tiendanube, mayoristas y un local. Lo que importa: stock por talle/color, rentabilidad por canal (con comisiones de ML), cuenta corriente de mayoristas, caja del local.

### 2.2 Reportes de productos

| Reporte | URL | Filtros [pantalla] | Columnas [pantalla] | Cálculo de cada columna | Export | Recomendación |
|---|---|---|---|---|---|---|
| Stock de productos | `stock.aspx` | Depósito, Tipo (Todos / Productos-Variantes / Combos), Estado (activos / inactivos), Rubro, Subrubro, Nombre o código, "Agrupar por producto" | Depósito, Producto (nombre, tipo, código), Stock Tot., Stock Res., Stock Disp., Stock Fut., Costo interno s/IVA, Precio, Valor total, Costo total. Agrupado: sin depósito y "Costo unitario" | Stock = físico del depósito; Reservado = comprometido por órdenes de venta pendientes; Disponible = Stock − Reservado; Futuro = Disponible + pendiente de recibir por órdenes de compra [inferido: confirmar con 06-inventario]; Valor total = Stock × Precio; Costo total = Stock × Costo interno [inferido por nombres `Valor`, `CostoTotal`]. Combos: stock calculado desde sus componentes por depósito [pantalla, aviso de la página] | Excel | **Replicar.** Es el reporte de stock valorizado; agregar talle/color y canal |
| Stock mínimo | `stockMinimo.aspx` | Tipo, Estado, Rubro, Subrubro | Depósito, Producto, Rubro, Subrubro, Stock, Stock disp., Stock mínimo | Marca en rojo cuando `StockDisponible <= StockMinimo` [script] | Excel | **Fusionar** con Stock (filtro "debajo del mínimo") y con la alerta diaria |
| Rentabilidad de productos | `rentabilidad-de-productos.aspx` | Producto/variante, Fecha desde/hasta | Producto, Cant. ventas, Precio unit. prom. s/IVA, Cant. compras, Costo interno s/IVA, % Rent., Rent. total; totales por moneda | Precio prom. = Σ neto vendido / Σ unidades en el período. Costo = **último** costo interno cargado (no el histórico) [pantalla, texto de ayuda]. Rent. total = Σ neto − unidades × costo; % = Rent. total / costo total × 100 [inferido]. Verde si > 60 %, gris si ≤ 0 [script] | Excel + detalle | **Fusionar** con Rentabilidad por venta en un único reporte de margen, con costo histórico y comisión del canal |
| Rentabilidad por venta | `rentabilidad-de-productos-det.aspx` | Producto, Rubro, Subrubro, Fechas | Fecha, Comprobante, Producto, Precio unit. s/IVA, Costo interno s/IVA, Cant., % Rent., Rent. total | Por renglón facturado: precio del comprobante; con bimoneda usa el tipo de cambio de la factura [pantalla]. Rent. = (precio − costo) × cant. [inferido] | Excel + detalle | **Fusionar** (ver arriba) |
| Entradas y salidas | `historicoStock.aspx` | Depósito, Movimiento (Actualización masiva, Cambio de depósito, Compra, Migración, Modificación manual, Venta), Producto, Fechas, Nro ref./Obs. | Fecha, Depósito, Acción (enlace al comprobante), Código, Producto, Cant. modificada, Stock actualizado, Observaciones, Modificado por | Es el kardex: una fila por movimiento con el saldo resultante [script] | Excel | **Replicar** (ya lo cubre el kardex de 06-inventario) |
| Detalle de reservas | `reservasDetalle.aspx` | Código/nombre, Fechas | Depósito, Cliente, Fecha, Origen, Estado de la orden, Nro orden, Producto, Cantidad (y presentación) | Solo órdenes de venta pendientes [pantalla]. Acción masiva "Cancelar reservas" por cuenta de integración y rango de fechas, con motivo (`cancelarReservas`) [script] | Excel | **Replicar** como vista de reservas; la cancelación masiva solo con permiso |
| Ranking de productos y servicios | `rnk-conceptos.aspx` | Tipo, Estado, Rubro, Subrubro, Fechas, Punto de venta, Ordenar (importe / cantidad) | Producto, Rubro, Subrubro, Cantidad, Total sin IVA; totales por moneda | Σ unidades y Σ neto facturado por producto en el período [inferido] | Excel | **Replicar**, con filtro por canal y agrupado por modelo (sin talle) |
| Historial de compras | `historicoCompras.aspx` | Proveedor (rótulo dice "Cliente"), Producto, Fechas | Fecha, Comprobante, Proveedor, Documento, Código, Producto, Moneda, Precio unit., IVA, Bonif., Cant. | Renglones de comprobantes de compra [script] | Excel | **Replicar** (sirve para ver evolución de costo) |
| Ventas por cliente | `productosPorCliente.aspx` | Producto, Fechas | Cliente, Cantidad, Monto total, Ver detalle | Para un producto: quién lo compró, Σ unidades y Σ importe [script] | Excel + detalle | **Descartar**: en ML el cliente es anónimo; lo cubre Compras por cliente para mayoristas |

### 2.3 Reportes de gestión

| Reporte | URL | Filtros | Columnas | Cálculo | Export | Recomendación |
|---|---|---|---|---|---|---|
| Cuenta corriente | `cc.aspx` | Cliente/proveedor, Ver como (cliente / proveedor), Modo (fecha emisión / contable), Fechas, Ver saldos en ($ total convertido, U$S total convertido, solo comprobantes en $, solo en U$S), "solo pendientes" | Vista detallada: comprobante, fecha, importe, saldo, cobros aplicados. Vista simple: Fecha, Tipo, Comprobante, Descripción, Mda. original, T. de cambio, Moneda, Importe, Pendiente, Saldo | Saldo corrido = saldo previo + debe − haber. Si hay fecha desde, primera fila "saldo previo" (`EsInfoParcial`). Convierte con el tipo de cambio guardado en cada comprobante [pantalla] | Excel, PDF, **Enviar por mail** | **Replicar** (mayoristas). Detalle en 03-cobranzas |
| Saldos de clientes | `saldosClientes.aspx` | Cliente, Fecha hasta, Moneda, Tags | Cliente, Tags, Documento, Saldo; total | Saldo de cuenta corriente al corte [script]. Mail masivo "consulta de pago" con detalle de deuda | Excel | **Replicar** |
| Cobranzas pendientes | `cobranzasPendientes.aspx` | Cliente, Estado (por vencer / vencidas), Vendedor, Fechas, Filtro de condición, Agrupar por cliente | Fecha, Vencimiento, Cliente, Documento, Comprobante, Moneda, Neto, IVA, Total, Saldo (en vencidas, marcado) | Facturas con saldo > 0; vencida si vencimiento < hoy [inferido]. Acciones: cobranza masiva, mail masivo, calendario | Excel | **Fusionar** con Saldos de clientes (vista "por comprobante") |
| Saldos de proveedores | `saldosProveedores.aspx` | Proveedor, Modo (emisión / contable), Fecha hasta, Moneda, Tags | Proveedor, Documento, Saldo | Igual que clientes, del lado compras | Excel | **Replicar** (chico) |
| Cuentas a pagar | `cuentasPagar.aspx` | Proveedor, Vencimiento (vencidas / próximas, al 1.º o 2.º vencimiento), Fechas, Moneda | Fecha, Fecha contable, 1.º venc., 2.º venc., Proveedor, Documento, Teléfono, Comprobante, Saldo | Compras con saldo > 0. Acciones: pago masivo (fecha, forma, caja o banco, TC) y calendario | Excel | **Fusionar** con Saldos de proveedores |
| Pagos a proveedores | `pagoprov.aspx` | Proveedor, Fechas, Moneda | Número, Fecha, Proveedor, Comprobante, Fecha emisión, 1.º y 2.º venc., Imp. grav., IVA, Total, Saldo | Una fila por imputación pago → compra (o "a cuenta") [script] | Excel | **Replicar** como listado de pagos con filtros (no reporte aparte) |
| Ranking de clientes | `rnk-clientes.aspx` | Fechas, Moneda, Provincia, Ciudad, Tags | Razón social, Tags, Documento, Provincia, Ciudad, Vendedor, Cantidad, Total sin IVA; detalle | Σ comprobantes y Σ neto por cliente [inferido] | Excel + detalle | **Replicar** solo para mayoristas |
| Ventas por canal | `ventas-por-integracion-mensual.aspx` | Período (hoy, mes, 3 m, 6 m, personalizado), Moneda, Fechas | Tabla canal × mes (la arma el servidor en HTML) + gráfico | Ventas netas sin IVA por origen: App, cada integración (ML, TN) y PDV [pantalla, widget] | Excel | **Replicar** (es el reporte clave para Deutsch) |
| Ventas por punto de venta | `ventas-por-pdv-mensual.aspx` | Igual | Punto de venta × mes + gráfico | Neto por punto de venta ARCA | Excel | **Fusionar** con Ventas por canal (dimensión opcional) |
| Ventas por condición de venta | `ventasPorCondicion.aspx` | Fechas | Punto de venta, Condición, Cantidad, Total neto; detalle por comprobante | Agrupa por condición de venta (contado, cta. cte., etc.) | Excel + detalle | **Fusionar** con Ventas por canal (dimensión) |
| Compras por cliente | `comprasPorCliente.aspx` | Cliente, Fechas, Moneda | Producto, Cantidad, Monto, detalle | Qué productos compró un cliente | Excel + detalle | **Replicar** (ficha del mayorista) |
| Tracking horas | `trackingHora.aspx` | Cliente, Fechas | Razón social, Usuario, Horas facturables, No facturables, Total | Suma de horas cargadas en la herramienta de tracking | Excel | **Descartar**: Deutsch no vende horas |
| Comisiones por vendedor | `comisiones.aspx` | Email del usuario, Fechas, Moneda | Usuario, Importe, Total fact., % comisión, Comisión a pagar | Comisión = Importe (neto facturado por el usuario) × % comisión del usuario [script + campo `porcentajeComision`] | Excel + detalle | **Descartar por ahora** (pregunta 11.3) |
| Ventas mensuales | `ventasDelMes.aspx` | Año, Mes, Tags, Moneda | Día, Monto, IVA, Total | Facturado por día del mes | Excel | **Fusionar** con Ventas por canal (agrupación por día) |
| Turnos PDV | `turnos-pdv.aspx` | Fechas, Estado (abierto / cerrado), Punto de venta, Caja, Usuario | Turno, Estado, Usuario, Apertura, Cierre, Total del turno (teórico), Efectivo ingresado, Diferencia de caja (rojo < 0, verde > 0); detalle | Diferencia = Efectivo ingresado − Total teórico [script] | Excel | **Replicar** para el local (ver 05-tesoreria-pos) |
| Comparativo | `ventas-vs-compras.aspx` | Incluir cotizaciones, Moneda | Mes, Compras, Ventas, Pagos, Cobranzas (12 meses) + gráfico de barras con detalle por barra | Σ por mes de cada documento [script] | detalle Excel | **Fusionar** en el tablero de gestión |
| Egresos por CC | `compras-por-categoria.aspx` | Fechas, Cotizaciones, Moneda | Centro de costo, Importe + torta | Σ compras por centro de costo | detalle | **Fusionar** en un solo reporte de CC |
| Egresos mensuales por CC | `compras-por-categoria-mensual.aspx` | Año, Cotizaciones, Moneda, Incluir IVA | CC × mes | Igual, por mes | Excel | **Fusionar** |
| Ingresos vs egresos por CC | `IngresosEgresosCategorias.aspx` | Fechas, Cotizaciones, Moneda, Incluir IVA | Categoría (árbol padre/hijo), Ingresos, Egresos, Saldo | Saldo = Ingresos − Egresos por CC | Excel + detalle | **Fusionar** (queda como el único reporte de CC) |
| Liquidez anual | `utilidad.aspx` | Año, Moneda | Mes; Ingresos: Ventas, Cajas/Bancos, Total; Egresos: Compras, Cajas/Bancos, Total; Ganancia | Sin impuestos. Movimientos de caja/banco que no vienen de una venta o compra van en su columna; Ganancia = Total ingresos − Total egresos [pantalla] | Excel | **Fusionar** con Comparativo |
| Saldos de liquidez | `flujoIngresosEgresos.aspx` | Fechas, Moneda | Entidad (bancos y cajas), Ingresos, Egresos, Total | Total = Ingresos − Egresos por cuenta en el período | Excel | **Replicar** como resumen de tesorería (05) |
| Ventas por destino | `ventasPorProvincias.aspx` | Fechas | Provincia, Cantidad, Total neto; detalle | Agrupa ventas por provincia del cliente | Excel + detalle | **Replicar** barato si la orden trae provincia de envío (ML y TN la traen) |
| Compras por destino | `comprasPorProvincias.aspx` | Fechas | Provincia, Cantidad, Total neto | Igual en compras | Excel | **Descartar** (proveedores concentrados) |

### 2.4 Dashboard (`/v3/dashboard`) [pantalla]

Encabezado "Datos actualizados al cierre del día anterior" (no es tiempo real) y botón **Personalizar** que abre un panel con categorías Todas, Ventas, Compras, Inventarios, Finanzas.

| Widget (id interno) | Qué muestra |
|---|---|
| Ventas del mes sin IVA (`getSales`) | Neto facturado en el mes |
| Pendiente de cobro (`pendingBills`) | Saldo de facturas impagas |
| Unidades vendidas (`unitsSold`) | Unidades del mes |
| Ventas vs compras (`salesVsBuys`) | Barras semestrales, ventas y compras por mes |
| Ranking de clientes (`customerRanking`) | Top clientes, última semana |
| Cuentas a pagar (`pendingPayments`) | Compras impagas con comprobante, proveedor, fecha, vencimiento, importe; "Ver todas" |
| Posición IVA (`vatPosition`) | IVA ventas − IVA compras, mes actual o anterior |
| Ventas por canal (`salesByChannel`) | Neto sin IVA por canal: App, integraciones y PDV |
| Stock mínimo (`minimumStock`) | Productos y combos debajo del mínimo |
| Accesos rápidos | Atajos |

Qué widgets ve cada usuario se decide en su ficha (ver 2.6).

### 2.5 Datos generales de la empresa (`/modulos/miCuenta/datosGenerales.aspx`, `empresa.js`)

Mi cuenta (`/v3/account`) es un tablero de tarjetas: Empresa, Facturación y comprobantes, Configuración impositiva, Preferencias, Avisos y alertas, Empresas adicionales, API. El menú lateral de las páginas viejas lista: Datos generales, Usuarios, Centros de costos, Moneda; Condiciones de venta, Puntos de venta ARCA, Tipos de comprobantes, Formato de factura, Facturador automático; Actividades económicas, Agente de percepción, Agente de retención, IIBB, Fechas de cierre, IVA Simple; Generales, Observaciones predeterminadas, Parámetros, Campos de productos, Punto de venta (PDV), Acceso clientes; Envío de comprobantes, Avisos de vencimientos, Alertas, Notificaciones; Administrar empresas; Credenciales [pantalla].

Campos en sección 3.1. Acciones: Guardar cambios (`guardar`), subir logo (`/subirImagenes.ashx?...&opcionUpload=LogoEmpresas`), eliminar logo (`eliminarFoto`, **ojo: es un GET con efecto**).

### 2.6 Usuarios (`usuarios.aspx`, `usuariose.aspx`, `usuariosAdic.js`)

- **Listado:** buscador por email; columnas Nombre (email), Tipo de acceso; acciones editar y eliminar (confirmación "¿Está seguro que desea eliminar al usuario …?"). Barra "Usuarios utilizados: x %" con tope por plan y botón "Actualizar plan" [pantalla].
- **Alta/edición:** email, contraseña, nivel de seguridad, comisión %, descuento máximo %, activo, widgets del dashboard, módulos o permisos según el nivel, y la tabla de accesos por empresa (sección 3.2 y 7).

### 2.7 Preferencias generales (`preferenciasGenerales.aspx`, `preferencias.js`)

Plazo de vencimiento de cobro en facturas de venta (1, 7, 10, 15, 20, 30, 45, 60, 90 días), copias de PDF a imprimir (1 a 3), "Usar fecha para facturación de servicios". La página trae además los modales de **verificación en dos pasos** para toda la cuenta (código por email de 6 dígitos, reenvío cada 1 min, bloqueo de 5 min tras intentos fallidos; para desactivar pide la contraseña) [pantalla + script: `guardarMFA`, `enviarCodigoActivacionMfa`].

### 2.8 Parámetros (`parametros.aspx`)

Decimales en importes de productos (1-3, hoy 2), decimales de stock (enteros o 1-4, hoy enteros), preferencia de redondeo (estándar, a entero múltiplo de 1, 2, 5 o 10: se usa en aumentos masivos, rentabilidad y combos con precio automático), coeficiente VPS para remitos, precio unitario con IVA incluido (hoy sí), permitir vender sin stock (hoy no), actualizar el costo interno al cargar una compra (hoy sí), respetar bonificaciones al actualizar ese costo (hoy no) [pantalla]. El script envía además `comprasDescuentosCompuestos` y `valuacionInventario`, que no se ven en este plan [script].

### 2.9 Avisos y alertas

`/modulos/miCuenta/alertas.aspx`: una casilla y una lista de emails (separados por coma) por tipo de alerta [pantalla]:

| Alerta | Cuándo avisa |
|---|---|
| Stock mínimo | Mail diario con productos que llegaron al mínimo |
| Cheques | Cheques de terceros a vencer o vencidos sin depositar, propios a debitar |
| Órdenes de venta | Órdenes vencidas |
| Presupuestos | Presupuestos próximos a expirar |
| Inconsistencias en integraciones | Publicaciones mal configuradas (SKU distinto entre Contabilium y la integración) |
| Otras alertas | Generales |

`/alertas.aspx` (menú Herramientas › Configurar alertas) es otra cosa: **alertas por importe** definidas por el usuario. Modal "Definición de alertas": "Avisarme cuando [el pago a un proveedor es | el cobro a un cliente es] [mayor o igual que | menor o igual que] [importe]". Listado con eliminar; las alertas disparadas aparecen en la campana y se pueden ocultar (`esconderAlertaGenerada`) [pantalla + script: `guardarAlertas`, `cargarEntidad`, `delete`, `getResults`]. Hoy no hay ninguna creada.

En el mismo grupo hay Envío de comprobantes, Avisos de vencimientos y Notificaciones (`envioComprobantes.aspx`, `avisosVencimiento.aspx`): son de 01-facturacion y 03-cobranzas.

### 2.10 Empresas adicionales (`/v3/account/additionalCompany`) [pantalla]

Pantalla v3 "Administrar empresas": tarjeta "Empresa actual" (razón social, marca Predeterminada, domicilio, CUIT y condición de IVA), lista "Tus otras empresas" con filtro Activas y botón **Nueva empresa**. Deutsch no tiene ninguna. Cada empresa adicional es otra razón social con su CUIT, puntos de venta, cajas y depósitos, y el usuario cambia de empresa desde el menú; los usuarios se habilitan por empresa en la tabla de 7.3 [inferido].

## 3. Entidades y campos

### 3.1 Empresa (datos generales) [pantalla + script]

| Campo | Tipo | Oblig. | Valores / regla |
|---|---|---|---|
| Logo | imagen | no | JPG, PNG o GIF; recomendado 200×60 px; máx. 200 KB. Sale en los comprobantes |
| Razón social | texto 128 | sí | Para cambiarla "contactá a soporte" (no editable libremente) |
| Categoría impositiva | lista | sí | Exento, Responsable Inscripto, Responsable no inscripto, Monotributista. Pasar de MO a RI o al revés pide confirmación: hay que cambiar alícuotas de productos sincronizados, rehabilitar factura electrónica y crear un punto de venta nuevo |
| CUIT/CUIL | texto 13 | sí | Valida dígito verificador (`CuitEsValido`); para cambiarlo, soporte |
| Personería | lista | sí | Física, Jurídica |
| Inicio de actividades | fecha | sí | dd/mm/aaaa |
| Email | email 128 | sí | |
| Provincia, Ciudad | listas | sí | Ciudad depende de provincia |
| Domicilio | texto 100 | sí | Domicilio fiscal |
| Piso/depto, Código postal | texto 10 | no | |
| Teléfono | área 5 + número 15 | no | Solo números |
| IIBB, exento IIBB, email de alertas, celular, contacto | | | Los manda el script; se editan en otras pantallas (IIBB en Configuración impositiva) [script] |
| Tipo de cambio global, "actualizar integraciones con el TC" | número, casilla | | Modal compartido; es de moneda (07) |

### 3.2 Usuario adicional [pantalla + script]

| Campo | Tipo | Oblig. | Valores / regla |
|---|---|---|---|
| Email | email 128 | sí | Es el usuario de ingreso |
| Contraseña | texto 20 | sí | |
| Nivel de seguridad | lista | sí | A total, B restringido, T tracking horas, C personalizado |
| Comisión % | decimal | no | 0 a 99, 2 decimales. Oculto en T |
| Descuento máx. % | entero 3 dígitos | no | Oculto en T y en C |
| Activo | casilla | | Inactivo no entra |
| Widgets del dashboard | 9 casillas | | Por usuario |
| Módulos (B) | 7 casillas | | |
| Funcionalidades y permisos (C) | 113 casillas | | Ver 7.2 |
| Accesos por empresa | casillas | | Empresa → puntos de venta, cajas, depósitos |

Tope de usuarios según plan ("Usuarios utilizados: 10 %").

### 3.3 Preferencias y parámetros

| Campo | Valores | Hoy en Deutsch |
|---|---|---|
| Vencimiento de cobro por defecto | 1, 7, 10, 15, 20, 30, 45, 60, 90 días | (sin dato) |
| Copias de PDF | 1-3 | |
| Usar fecha de servicio en facturas | sí/no | |
| Verificación en dos pasos (cuenta) | sí/no | |
| Decimales en precios | 1-3 | 2 |
| Decimales en stock | 0-4 | 0 (enteros) |
| Redondeo | estándar; entero múltiplo de 1, 2, 5, 10 | estándar |
| Coeficiente VPS en remitos | decimal | vacío |
| Precio con IVA incluido | sí/no | sí |
| Vender sin stock | sí/no | no |
| Actualizar costo desde compras | sí/no | sí |
| Respetar bonificaciones al actualizar costo | sí/no | no |

### 3.4 Alertas

- **Alerta del sistema** (miCuenta/alertas): tipo (stock mínimo, cheques, órdenes de venta, presupuestos, integraciones, otras), activa, emails separados por coma.
- **Alerta por importe** (`/alertas.aspx`): entidad (pago a proveedor / cobro de cliente), condición (≥ / ≤), importe.

## 4. Flujos y estados

Los reportes no tienen estados. Los dos flujos relevantes:

```mermaid
flowchart LR
  F[Filtros] -->|Buscar| R[getResults paginado]
  R --> T[Tabla + totales]
  T -->|Ver detalle| D[getDetail: comprobantes de la fila]
  F -->|Exportar| X[export: arma Excel en el servidor] --> L[Enlace Descargar]
```

```mermaid
flowchart TD
  N[Nivel de seguridad] -->|A total| A[Todo]
  N -->|B restringido| B[Módulos enteros]
  N -->|C personalizado| C[Pantallas + acciones]
  N -->|T tracking| T[Solo horas]
  A & B & C --> W[Widgets del dashboard]
  A & B & C --> E[Empresa → PDV, cajas, depósitos]
```

Turno PDV: Abierto → Cerrado (con diferencia de caja). Ver 05-tesoreria-pos.

## 5. Reglas de negocio y cálculos

| Regla | Fórmula | Ejemplo | Origen |
|---|---|---|---|
| Stock disponible | Disponible = Stock − Reservado | 10 − 3 = 7 | [script] nombres de campos; [inferido] fórmula |
| Stock futuro | Futuro = Disponible + pendiente de órdenes de compra | 7 + 12 = 19 | [inferido] |
| Valorización | Valor = Stock × Precio; Costo total = Stock × Costo interno s/IVA | 10 × $20.000 = $200.000; 10 × $9.000 = $90.000 | [inferido] |
| Combos | stock del combo = mín. (stock componente / cantidad en el combo) por depósito | componente A 10, B 4, 2 de B por combo → 2 | [pantalla] aviso + [inferido] fórmula |
| Stock mínimo | se marca si Disponible ≤ Mínimo | 2 ≤ 3 → alerta | [script] |
| Rentabilidad de productos | Precio prom. = Σ neto / Σ unid.; Rent. total = Σ neto − unid. × último costo; % = Rent. / (unid. × costo) × 100 | 10 u., neto $250.000, costo $15.000 → rent. $100.000, 66,7 % | [pantalla] "toma el último costo"; [inferido] % |
| Rentabilidad por venta | por renglón: (precio s/IVA − costo) × cant.; bimoneda con el TC de la factura | (25.000 − 15.000) × 2 = 20.000 | [pantalla]; [inferido] |
| Semáforo de rentabilidad | verde > 60 %, gris ≤ 0 | | [script] |
| Comisión de vendedor | Comisión = neto facturado del usuario × % comisión | $1.000.000 × 3 % = $30.000 | [script] campos; [inferido] base neta |
| Diferencia de caja | Efectivo ingresado − Total teórico | 98.500 − 100.000 = −1.500 (rojo) | [script] |
| Cuenta corriente | saldo corrido = saldo previo + facturas − cobros; con "desde", fila de saldo previo | | [script] |
| Conversión de moneda en saldos | cada comprobante al TC guardado en él | | [pantalla] |
| Liquidez anual | Ganancia = (Ventas + ingresos caja/banco) − (Compras + egresos caja/banco), sin impuestos | | [pantalla] |
| Ingresos vs egresos por CC | Saldo = Ingresos − Egresos; IVA opcional; cotizaciones opcionales | | [pantalla] |
| Vencida | fecha de vencimiento < hoy y saldo > 0 | | [inferido] |
| Redondeo de precios | estándar o a entero múltiplo de N (aumentos masivos, rentabilidad, combos) | $12.343 múltiplo de 10 → $12.340 o $12.350 [inferido: confirmar si es hacia arriba] | [pantalla] |
| VPS en remitos | vacío: importe sin IVA; con valor: importe × coeficiente | $1.000 × 0,50 = $500 | [pantalla] |

## 6. Llamadas al servidor

Todas son POST JSON salvo indicación. Ninguna se llamó.

| Método | Qué hace | Dato que toca |
|---|---|---|
| `<reporte>.aspx/getResults` | Lista filtrada y paginada | lectura |
| `<reporte>.aspx/export`, `exportDetalle` | Genera Excel | archivo temporal |
| `getDetail`, `GetResultsDetalle`, `obtenerDetalle`, `getResultsRnkClientesDetalle` | Detalle de una fila | lectura |
| `getResultGrafico`, `obtenerVentas/Compras/Pagos/Cobranzas`, `obtenerCompras` | Datos del gráfico | lectura |
| `rnk-conceptos.aspx/ddlSubRubro`, `stockMinimo.aspx/ddlSubRubro` | Subrubros de un rubro | lectura |
| `reservasDetalle.aspx/ObtenerCuentas`, `cancelarReservas` | Cuentas de integración; **cancela reservas masivamente** | reservas, órdenes |
| `cobranzasPendientes.aspx/generarCobranza`, `envioMailMasivo`, `obtenerCalendario` | **Cobranza masiva**, mail de deuda, calendario | cobranzas, caja |
| `cuentasPagar.aspx/generarPagoMasivo`, `obtenerCalendario` | **Pago masivo** | pagos, caja/banco |
| `saldosClientes.aspx/envioMailMasivo`, `common.aspx/EnviarCC` | Mail de cuenta corriente | email |
| `common.aspx/getResultsCtaCte(Simple)`, `obtenerSaldoPorMoneda`, `ExportarCC(PDF)` | Cuenta corriente | lectura |
| `datosGenerales.aspx/guardar` | Guarda datos de empresa | empresa |
| `datosGenerales.aspx/eliminarFoto` (**GET con efecto**) | Borra el logo | logo |
| `/subirImagenes.ashx?opcionUpload=LogoEmpresas` | Sube logo | archivo |
| `usuarios.aspx/getResults`, `delete` | Lista / borra usuario | usuarios |
| `usuariose.aspx/guardar`, `guardarAddinUsuariosPersonalizados` | Guarda usuario con accesos; activa el adicional pago | usuarios, facturación del plan |
| `preferenciasGenerales.aspx/guardar`, `guardarMFA`, `enviarCodigoActivacionMfa`, `getMfa*LockStatus` | Preferencias y 2FA | cuenta |
| `parametros.aspx/guardar` | Parámetros | cuenta |
| `miCuenta/alertas.aspx` (script propio) | Guarda alertas del sistema | cuenta |
| `alertas.aspx/guardarAlertas`, `delete`, `getResults`, `cargarEntidad`, `esconderAlertaGenerada` | Alertas por importe | alertas |

## 7. Permisos

### 7.1 Niveles de seguridad [script `changeTipo`]

| Código | Nivel | Qué se configura |
|---|---|---|
| A | Acceso total | Todo. Solo comisión % y descuento máx. % |
| B | Acceso restringido | Elige módulos enteros (7 casillas `chkModulos_n`) + widgets + comisión y descuento |
| T | Tracking horas | Solo carga horas. Sin comisión ni descuento |
| C | Acceso personalizado | Permisos granulares (abajo) + widgets + comisión. En planes chicos tiene costo extra (`guardarAddinUsuariosPersonalizados`) |

Módulos del nivel B: 1 Proveedores y compras, 2 Clientes y ventas, 3 Tesorería, 4 Reportes, 5 Herramientas, 7 Contabilidad, 8 Inventarios.

Los permisos se guardan como una cadena `#-#id#-#id…` con los ids de las casillas marcadas; los widgets se mandan siempre, los desmarcados con sufijo `_unchecked` [script]. "Seleccionar todas las opciones" marca funcionalidades, permisos y widgets.

### 7.2 Lista completa de permisos granulares (nivel C) [pantalla]

Dos tipos: **funcionalidad** (`chkFuncionalidades_<módulo>_<id>`: acceso a una pantalla) y **permiso** (`chkPermisos_<id>`: acción crear, modificar o eliminar). En total 113 casillas más 9 widgets.

**Proveedores y compras** (10)
- Pantallas: Administrar clientes y proveedores (52), Administrar órdenes de compra (118), Administrar pagos (50), Administrar compras (33).
- Acciones: Crear compras (3), Modificar compras (6), Eliminar compras (9), Crear pagos (5), Modificar pagos (8), Eliminar pagos (11).

**Clientes y ventas** (25)
- Pantallas: Administrar clientes y proveedores (52), cobranzas (30), facturación (35), listas de precios (69), órdenes de venta (132), presupuestos (54), productos y servicios (38), remitos (148), abonos (27); Integraciones (104); Modificación masiva de precios de listas (163); Reglas de sincronización (280); Sincronización MercadoLibre y Tiendanube (126).
- Acciones: Crear / Modificar / Eliminar ventas (12 / 14 / 16); cobranzas (13 / 15 / 17); promociones (34 / 36 / 38); tarjetas de beneficio (39 / 40 / 41).

**Tesorería** (16)
- Pantallas: Administrar bancos (2), cajas (61), cheques (4), movimientos de fondos (89); Movimientos bancarios (91).
- Acciones: Arquear cajas (31), Configurar cajas (30); Crear / Modificar / Eliminar movimientos bancarios (18 / 21 / 24), movimientos de caja (20 / 23 / 26), movimientos de fondos (19 / 22 / 25).

**Reportes** (43, uno por reporte): Agentes de recaudación (124), CM Sifere Web (146), Cobranzas pendientes (82), Comisiones (128), Comparativo (24), Compras por cliente (98), Compras por provincias (151), Cuenta corriente (8), Cuentas a pagar (13), Egresos mensuales por CC (107), Egresos por CC (12), Entradas y salidas (108), Historial de compras (154), Ingresos vs egresos por CC (155), IVA compras (15), IVA ventas (17), Libro IVA Digital / CITI (10), Liquidez anual (97), Pagos a proveedores (18), Percepciones (88), Posición IVA (153), Productos por cliente (96), Ranking de clientes (20), Ranking de productos y servicios (21), Rentabilidad de productos (111), Rentabilidad detallada (131), Reservas detalle (140), Retenciones (19), Retenciones ARBA (282 y 283), Saldos de clientes (129), Saldos de liquidez (141), Saldos de proveedores (130), Stock (23), Stock mínimo (152), Stock por despacho (161), Tracking hora (63), Turnos PDV (279), Ventas mensuales (106), Ventas por condición de venta (156), Ventas por integración mensual (120), Ventas por provincias (150), Ventas por punto de venta mensual (127).

**Herramientas** (3): Explorador de archivos (43), Importación masiva (46), Tracking hora (25).

**Contabilidad** (13)
- Pantallas: Administrar asientos manuales (81), Balance general (83), Crear asiento de ajuste por inflación (157), Estado de resultado (87), Libro diario (79), Libro diario copiativo (136), Libro mayor (80), Modificar cuentas masivamente (147), Plan de cuentas (78), Reprocesar asientos (95).
- Acciones: Crear / Modificar / Eliminar asientos manuales (27 / 28 / 29).

**Inventarios** (3): Administrar depósitos (112), Modificación de stock (115), Movimientos entre depósitos (114).

**Dashboard** (9 widgets, en todos los niveles): los de 2.4.

Observaciones:
- No hay permiso de solo lectura por pantalla: "Administrar X" da ver y, en los módulos sin acciones separadas (productos, presupuestos, órdenes, remitos, inventario), también editar [inferido].
- El script habilita `chkPermisos_32` y `_33` solo si está `chkPermisos_2`; esas casillas no aparecen en este plan [script].
- **Comisión %**: 0 a 99 con 2 decimales; la usa el reporte Comisiones. **Descuento máx. %**: hasta 3 dígitos, tope de bonificación que el usuario puede aplicar en una venta [inferido: confirmar en la ayuda].

### 7.3 Restricción por empresa, punto de venta, caja y depósito [pantalla + script]

Tabla "Establezca los accesos a las diferentes empresas": una fila por empresa (la principal y las adicionales) con casillas de Empresa, Puntos de venta/Sucursales, Cajas y Depósitos. Destildar la empresa destilda y deshabilita sus puntos de venta, cajas y depósitos. En Deutsch hoy: 1 empresa, 1 punto de venta, 1 caja ("Caja en pesos"), 1 depósito (el local).

### 7.4 Permisos que gobiernan este módulo

Cada reporte tiene su casilla (7.2, Reportes). La configuración de Mi cuenta no tiene permiso granular: solo la ve el usuario principal o de acceso total [inferido].

## 8. Efectos en otros módulos

- Los reportes son de lectura, **salvo cuatro acciones masivas** colgadas de ellos: cancelar reservas (inventario y órdenes), cobranza masiva (cobranzas, caja, cuenta corriente, asientos), pago masivo (pagos, caja/banco, asientos) y mails de deuda.
- **Parámetros** cambian el comportamiento de otros módulos: vender sin stock (órdenes, facturación, reservas), precio con IVA (cómo se cargan y muestran precios), decimales (precios y stock), redondeo (aumentos masivos, combos), actualizar costo desde compras (costo interno → rentabilidad y valorización).
- **Categoría impositiva** de la empresa define qué comprobantes se emiten (A/B vs C) y obliga a un punto de venta nuevo si cambia (01).
- **Restricción por depósito/caja/punto de venta** del usuario filtra qué puede usar en ventas, cajas e inventario.
- **Descuento máx. %** limita la bonificación al vender; **comisión %** alimenta el reporte Comisiones.
- **Alertas** solo mandan email; no bloquean nada.

## 9. Comparación con nuestro sistema

Estado: **Existe** (ya está), **Adaptar** (hay base, falta algo), **Nuevo** (no hay nada), **No** (descartado).

### 9.1 Reportes

| Reporte de Contabilium | Estado | Dónde / qué falta |
|---|---|---|
| Dashboard (9 widgets) | Adaptar | `apps/core/home.py` arma un inicio por rol con tarjetas de trabajo (despachar, preguntas, cobros, alertas); `apps/reports/views.py:SummaryView` da KPIs de ventas. Faltan widgets de "pendiente de cobro", "cuentas a pagar", "stock mínimo" y elegir widgets por usuario |
| Stock de productos (valorizado) | Adaptar | `apps/inventory/models.py:StockLevel` tiene físico y reservado por depósito; no hay **costo** ni stock futuro. Nuevo reporte en `apps/reports` cuando exista costo (02/04) |
| Stock mínimo | Nuevo | No hay campo de stock mínimo en `Variant` ni alerta. Lo más cercano: `stockouts()` en `apps/reports/queries.py` (agotados repetidos) y el aviso `orders.out_of_stock` |
| Rentabilidad de productos / por venta | Nuevo | `specs/reportes/requirements.md` lo deja fuera ("el costo vive en Contabilium"). Base existente: neto de ML (`apps/sales/models.py`, comisión y `seller_cost`). Falta costo histórico por variante |
| Entradas y salidas (kardex) | Adaptar | `StockMovement` con `on_hand_after`, tipo, origen y usuario: falta la pantalla con filtros (06-inventario) |
| Detalle de reservas | Adaptar | `StockMovement` tipo `reservation`/`release`; falta vista y cancelación masiva |
| Ranking de productos | Existe | `top_products()` en `apps/reports/queries.py`, pestaña Productos (`reports:products`) con talle y color |
| Historial de compras | Nuevo | Depende de compras (04) |
| Ventas por cliente (de un producto) | No | Descartado |
| Cuenta corriente, saldos de clientes, cobranzas pendientes | Adaptar | Mayoristas: `apps/wholesale` (`CustomerBalance`, pestaña `reports:wholesale` con saldos a favor y pendientes). Falta cuenta corriente con saldo corrido y vencimientos (03) |
| Saldos de proveedores, cuentas a pagar, pagos a proveedores | Nuevo | Depende de 04 |
| Ranking de clientes | Adaptar | `wholesale()` agrupa ventas por cliente mayorista; falta provincia, tags y detalle |
| Ventas por canal | Existe | `sales_table(group_by="canal")`, `channel_share()`, `sales_by_day()` en `apps/reports/queries.py`; mejor que Contabilium (bruto y neto de ML) |
| Ventas por punto de venta / por condición / mensuales | Adaptar | Agregar "punto de venta" y "condición de venta" como agrupaciones de `sales_table` cuando exista facturación propia (01); día/semana/mes ya existe |
| Compras por cliente | Adaptar | Ficha del mayorista en `apps/wholesale`: falta "qué productos compró" |
| Tracking horas | No | |
| Comisiones por vendedor | Adaptar (si se confirma) | `wholesale()` ya separa ventas por quien cargó el pedido (`placed_by`); falta % de comisión en el usuario |
| Turnos PDV | Nuevo | Depende de 05 |
| Comparativo, liquidez anual, saldos de liquidez | Nuevo | Dependen de compras, cobranzas y tesorería (04, 05) |
| Egresos / ingresos por CC (3 reportes) | Nuevo | Depende de centros de costo (07); un solo reporte |
| Ventas por destino | Adaptar | Si `SalesDocument` guarda provincia de envío, es una agrupación más de `sales_table` |
| Compras por destino | No | |
| Exportar a Excel | Existe | `apps/reports/excel.py`, rutas `*_excel` en `apps/reports/urls.py` |
| Operación (respuesta, despacho, Flex, calor por hora) | Existe, sin equivalente en Contabilium | `OperationsView` |

### 9.2 Configuración

| Funcionalidad | Estado | Dónde / qué falta |
|---|---|---|
| Datos de la empresa (razón social, CUIT, IVA, inicio de actividades, domicilio fiscal, logo) | Nuevo | No hay modelo. Lo más parecido: `apps/wholesale/models.py:StoreSettings` (datos bancarios y textos de la tienda mayorista). Hace falta un `CompanySettings` único en `apps/core` |
| Usuarios: alta, email, contraseña, activo | Existe | `apps/accounts/models.py:User`, vistas `accounts:user_list/user_create/user_edit/user_toggle_active` |
| Niveles de seguridad | Adaptar | Nuestros roles (`apps/accounts/roles.py`: Administrador, Depósito, Ventas, Vendedor) + permisos sumados/quitados por usuario (`UserPermissionDenial`) cubren A, B y C. T no hace falta |
| Permisos granulares | Adaptar | Hoy ~38 permisos en `ROLE_PERMISSIONS` / `PERMISSION_LABELS`. Hay que sumar los de facturación, cobranzas, compras, pagos, tesorería, cajas, inventario y un `reports.view_<reporte>` por grupo (ver 9.3) |
| Comisión % y descuento máx. % | Nuevo | Campos en `User` (o perfil) y validación en la venta manual |
| Widgets por usuario | Adaptar | `apps/core/home.py:kind_for` decide por rol; sumar preferencia por usuario en `UserPreference` si se quiere elegir |
| Restricción por depósito, caja, punto de venta | Nuevo | M2M usuario ↔ `Warehouse`, caja y punto de venta; filtrar en las vistas |
| Empresas adicionales | No | Deutsch opera una sola razón social |
| Preferencias generales (vencimiento por defecto, copias PDF, fecha de servicio) | Nuevo | Van en `CompanySettings`; "fecha de servicio" no aplica |
| Verificación en dos pasos | Nuevo | No hay 2FA en `apps/accounts` |
| Parámetros (decimales, redondeo, precio con IVA, vender sin stock, costo desde compras) | Nuevo | Hoy están fijos en código; `quantity_field` del inventario ya admite decimales. Llevar a `CompanySettings` solo los que Deutsch cambiaría (ver 11) |
| Alertas del sistema por email | Adaptar | `apps/alerts` (`AlertType` con roles destinatarios y `send_email`, 23 tipos). Faltan tipos: stock mínimo (diario), cheques a vencer, órdenes de venta vencidas, presupuestos por vencer. La "inconsistencia de SKU" ya existe como `catalog.unknown_sku`. Destinatarios por rol en vez de lista de emails: mejor |
| Alertas por importe (cobro/pago ≥ o ≤ X) | No | Poco valor; se descarta |
| Métricas de uso | Existe, sin equivalente | `apps/core/usage.py`, `core:usage` |
| Navegación | Existe | Cada reporte nuevo se registra en `apps/core/navigation.py` con su permiso |

### 9.3 Permisos de Contabilium → nuestros permisos

| Grupo de Contabilium | Nuestro equivalente | Estado |
|---|---|---|
| Clientes y proveedores | `wholesale.view_customeraccount`, `wholesale.manage_customers` | Adaptar (sumar clientes no mayoristas y proveedores) |
| Facturación, crear/modificar/eliminar ventas | `sales.view_salesdocument`, `sales.add_manual_order`, `sales.cancel_manual_order` | Adaptar (sumar `invoicing.issue_invoice`, `invoicing.issue_credit_note`; no existe "eliminar" un comprobante fiscal) |
| Cobranzas (crear/modificar/eliminar) | `wholesale.confirm_payment` | Adaptar → `receivables.add/change/delete_receipt` |
| Listas de precios, modificación masiva | ninguno | Nuevo `pricing.manage_pricelists`, `pricing.bulk_update` |
| Órdenes de venta, presupuestos, remitos, abonos | `sales.*` parcial | Nuevo por documento (02) |
| Productos y servicios | `catalog.view_variant`, `catalog.manage_links` | Adaptar (`catalog.change_product`) |
| Integraciones, sincronización ML/TN, reglas | `integrations.*`, `core.change_source_of_truth` | Existe |
| Promociones, tarjetas de beneficio | ninguno | No (lo hace cada canal) |
| Compras, órdenes de compra, pagos (crear/modificar/eliminar) | ninguno | Nuevo (04) |
| Bancos, cajas, cheques, mov. de fondos, mov. bancarios; arquear y configurar cajas | ninguno | Nuevo (05) |
| Reportes (43 casillas) | `reports.view_reports` (uno solo) | Adaptar: 5 permisos por familia (ventas, productos y stock, cuentas corrientes, tesorería y resultados, impositivos) en vez de 43 |
| Herramientas: importación masiva | `catalog.import_contabilium` | Adaptar |
| Contabilidad (13) | ninguno | Nuevo (07), un `accounting.view` y un `accounting.add_manual_entry` |
| Inventarios: depósitos, modificación de stock, movimientos | ninguno (solo `catalog.view_channel_stock`) | Nuevo (06) |
| Widgets | por rol en `home.py` | Adaptar |
| Usuarios, configuración | `accounts.manage_users` | Existe; sumar `core.change_company_settings` |

## 10. Fuera de alcance y descartes

| Qué | Motivo |
|---|---|
| Ventas por cliente (de un producto) | En ML (77 %) el comprador es anónimo; para mayoristas alcanza Compras por cliente |
| Tracking horas (reporte, herramienta y nivel T) | Deutsch no factura horas |
| Compras por destino | Pocos proveedores; no aporta |
| Alertas por importe de cobro/pago | Bajo valor; los avisos útiles ya van por tipo |
| Empresas adicionales | Una sola razón social (confirmar, pregunta 11.5) |
| Promociones y tarjetas de beneficio | Se gestionan en cada canal |
| 43 permisos de reporte | Se agrupan en 5 familias |
| Stock mínimo, Ventas mensuales, Ventas por PDV, por condición, Cobranzas pendientes, Cuentas a pagar, Egresos por CC (×3), Liquidez anual, Comparativo como pantallas separadas | Se fusionan (ver 2.2 y 2.3) |
| Reportes impositivos (IVA, CITI, SICORE, SIFERE, percepciones, retenciones) | Fuera de este documento; van con 01 y 04 o se dejan al contador |
| Dashboard "al cierre del día anterior" | El nuestro es en línea |
| Multimoneda en reportes | Deutsch vende en pesos; ver 07 |

## 11. Preguntas abiertas

| # | Pregunta | Para | Recomendación |
|---|---|---|---|
| 1 | ¿La rentabilidad se mide con el **último** costo (como Contabilium) o con el costo vigente a la fecha de la venta? | Deutsch / contador | Costo a la fecha de la venta (guardado en cada línea), y sumar comisión y envío de ML para tener margen real por canal |
| 2 | ¿Qué significa "Stock futuro" exactamente (¿suma órdenes de compra pendientes?) | verificar en Contabilium con datos | Definirlo como disponible + OC pendientes de recibir |
| 3 | ¿Se pagan comisiones a vendedores (mayorista o local)? ¿Sobre neto, total o cobrado? | Deutsch | Si no hay comisiones hoy, no hacer el reporte; si las hay, sobre neto cobrado |
| 4 | ¿Se usa el descuento máximo por usuario en el local o en mayorista? | Deutsch | Implementarlo solo en venta manual y local |
| 5 | ¿Hay o habrá otra razón social (empresa adicional)? | Deutsch | Una sola; diseñar `CompanySettings` como fila única |
| 6 | ¿Quién debe ver costos y rentabilidad? | Deutsch | Solo Administrador (permiso aparte de ver reportes) |
| 7 | ¿Precio con IVA incluido y sin vender sin stock como regla fija? | Deutsch | Sí, fijo: es lo que tiene hoy y lo que usan ML y TN |
| 8 | ¿Se quiere 2FA obligatorio para el panel? | Deutsch | Sí, al menos para Administrador (el panel maneja datos de clientes) |
| 9 | ¿Stock mínimo por variante o por producto? | Deutsch | Por variante (talle/color), con valor por defecto por producto |
| 10 | Base del % de rentabilidad: ¿sobre costo (markup) o sobre precio (margen)? | contador | Mostrar las dos columnas |

## 12. Tickets propuestos

### T1 · Configuración de la empresa y parámetros (M)
- **Alcance:** modelo único `CompanySettings` en `apps/core` con razón social, CUIT, condición de IVA, personería, inicio de actividades, IIBB, domicilio fiscal, email, teléfono, logo, vencimiento de cobro por defecto, decimales de precio y stock, redondeo, coeficiente VPS. Pantalla "Empresa" con permiso `core.change_company_settings`, registrada en `apps/core/navigation.py`.
- **Criterios:** CUIT con dígito verificador inválido se rechaza con mensaje; logo > 200 KB o no JPG/PNG/GIF se rechaza; cambiar la condición de IVA pide confirmación y queda en auditoría; solo Administrador ve la pantalla (test de permiso); el logo y los datos se leen desde un único helper que usa facturación.
- **Depende de:** nada. Bloquea 01-facturación.

### T2 · Usuarios: permisos nuevos, comisión, descuento y restricciones (L)
- **Alcance:** sumar a `apps/accounts/roles.py` los permisos de los módulos nuevos (9.3) agrupados por pantalla y acción, con etiquetas en castellano; reportes en 5 familias; campos comisión % y descuento máx. %; restricción por depósito, caja y punto de venta; widgets del inicio elegibles por usuario; 2FA por email para Administrador.
- **Criterios:** un usuario sin `reports.view_costs` no ve columnas de costo ni rentabilidad (ni en Excel); un usuario restringido a un depósito no puede mover stock de otro (403 + test); una venta manual con bonificación mayor al máximo del usuario se rechaza; con 2FA activo el login pide código y lo bloquea 5 min tras 5 intentos; tests de permisos para cada permiso nuevo.
- **Depende de:** los módulos que crean cada permiso (se suma de a poco).

### T3 · Reportes de stock y rentabilidad (L)
- **Alcance:** en `apps/reports`, pestaña "Stock" (por depósito o agrupado, filtros de rubro, estado, talle, color, "debajo del mínimo", columnas físico, reservado, disponible, futuro, costo, precio, valor y costo total), kardex con filtros, detalle de reservas, y "Rentabilidad" (por producto y por venta, con costo a la fecha, comisión y envío de ML, margen y markup, por canal). Campo stock mínimo por variante y aviso diario `inventory.below_minimum` en `apps/alerts`.
- **Criterios:** totales del Excel = totales en pantalla; disponible = físico − reservado en todos los casos de prueba; una venta de ML de $10.000 con costo $4.000, comisión $1.300 y envío $900 muestra margen $3.800; el aviso diario lista solo variantes con disponible ≤ mínimo y no se repite el mismo día; respuesta < 2 s con 12 meses.
- **Depende de:** costo por variante (02/04), M7.

### T4 · Reportes de cuentas corrientes, compras y tesorería (L)
- **Alcance:** cuenta corriente de cliente y proveedor con saldo corrido y saldo previo; saldos de clientes y proveedores con vista por comprobante y vencidos/por vencer; historial de compras; pagos; turnos del local con diferencia de caja; saldos de liquidez por caja y banco; comparativo mensual ventas/compras/cobros/pagos con ganancia (reemplaza Comparativo y Liquidez anual); ingresos vs egresos por centro de costo (reemplaza los tres de CC). Agrupaciones nuevas de `sales_table`: punto de venta, condición de venta, provincia.
- **Criterios:** el saldo final de la cuenta corriente coincide con la suma de comprobantes − cobros (test con datos inventados); el saldo previo con "desde" = saldo final hasta el día anterior; la diferencia de caja de un turno = efectivo contado − teórico; todos exportan a Excel con los filtros aplicados.
- **Depende de:** 03, 04, 05, 07.

### T5 · Avisos nuevos (S)
- **Alcance:** tipos de alerta en `apps/alerts` para cheques a vencer o sin depositar, órdenes de venta vencidas y presupuestos por vencer, con destinatarios por rol.
- **Criterios:** cada tipo se dispara una vez por objeto y día (dedupe); se puede apagar o cambiar roles desde la pantalla de tipos; test por tipo.
- **Depende de:** 02 y 05.
