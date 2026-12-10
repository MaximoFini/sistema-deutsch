# Ingeniería inversa de Contabilium

Objetivo: documentar lo que hace Contabilium en los módulos que Deutsch usa, con el detalle suficiente para reimplementarlo en este sistema sin volver a mirar Contabilium. Relevado el 2026-12-09 sobre la cuenta real de Deutsch (Plan Pro). La cuenta está vacía, así que lo que se describe sale de pantallas, scripts, ayuda pública y prueba controlada; cada afirmación dice de dónde viene.

## Documentos

| Archivo | Alcance |
|---|---|
| [01-facturacion.md](01-facturacion.md) | Comprobantes de venta (A, B, C, M, NC, ND, FCE MiPyme), CAE de ARCA, percepciones, PDF y formatos, envío, impresión masiva, abonos. Mi cuenta: facturación y comprobantes, puntos de venta ARCA, tipos y formatos, condiciones de venta |
| [02-circuito-comercial.md](02-circuito-comercial.md) | Presupuestos, órdenes de venta, remitos personalizados, productos y servicios, combos, atributos y variantes, listas de precios, clientes |
| [03-cobranzas-cuenta-corriente.md](03-cobranzas-cuenta-corriente.md) | Cobranzas, formas de cobro, retenciones sufridas, saldo a favor, cuenta corriente y saldos de clientes, cobranzas pendientes |
| [04-compras-pagos.md](04-compras-pagos.md) | Proveedores, órdenes de compra, comprobantes de compra (despacho, percepciones), pagos, retenciones emitidas, cuentas a pagar |
| [05-tesoreria-pos.md](05-tesoreria-pos.md) | Entidades y bancos, cajas (cierre y arqueo), cheques, movimientos de fondos, movimientos bancarios, punto de venta y turnos |
| [06-inventario.md](06-inventario.md) | Depósitos, modificación de stock, movimientos entre depósitos, reservas, kardex, reportes de stock |
| [07-contabilidad.md](07-contabilidad.md) | Plan de cuentas, asientos automáticos y manuales, balance general, estado de resultados, centros de costo, multimoneda y tipo de cambio |
| [08-reportes-configuracion.md](08-reportes-configuracion.md) | Reportes de productos y de gestión, datos de la empresa, usuarios y permisos, moneda |
| [plan-de-implementacion.md](plan-de-implementacion.md) | Decisiones transversales, los 17 tickets RC-01 a RC-17, orden en olas y preguntas abiertas priorizadas |

## Plantilla de cada documento

1. **Resumen.** Qué resuelve el módulo para Deutsch, en cinco líneas.
2. **Pantallas.** Por pantalla: URL, para qué sirve, filtros, columnas, acciones y exportaciones.
3. **Entidades y campos.** Tabla por entidad: campo, tipo, obligatorio, valores posibles, regla o validación.
4. **Flujos y estados.** Diagramas mermaid de estados y de conversiones entre documentos (por ejemplo, presupuesto → orden → factura → remito).
5. **Reglas de negocio y cálculos.** Cada regla con fórmula y un ejemplo numérico cuando haya números. Redondeos, multimoneda, IVA, descuentos.
6. **Llamadas al servidor.** Método → qué hace → qué dato toca. Sirve para no olvidar operaciones.
7. **Permisos.** Qué permisos de usuario de Contabilium gobiernan el módulo.
8. **Efectos en otros módulos.** Stock, caja, banco, cuenta corriente, asientos contables, reservas.
9. **Comparación con nuestro sistema.** Por funcionalidad: ya existe, hay que adaptarlo o es nuevo, con la ruta del código (`apps/...`).
10. **Fuera de alcance y descartes.** Lo que Contabilium hace y no conviene replicar, con el motivo.
11. **Preguntas abiertas.** Para Deutsch o para el contador, cada una con una recomendación.
12. **Tickets propuestos.** Pocos y grandes, agrupados por entregable: título, alcance, criterios de aceptación verificables, dependencias y tamaño (S, M, L o XL).

### Origen de cada dato

Cada regla, campo o cálculo lleva una etiqueta:

- **[pantalla]**: se ve en el HTML o en la interfaz.
- **[script]**: sale del JavaScript de la página (nombre de método, validación, cálculo).
- **[ayuda]**: sale de ayuda.contabilium.com o de la documentación pública de la API, con el enlace.
- **[ARCA]**: normativa o servicio web de ARCA, con el enlace.
- **[inferido]**: deducción propia sin confirmar. Va siempre con la pregunta que la confirmaría.

## Reglas para quien releva

- **Solo lectura.** Únicamente se leen páginas y scripts con GET. No se apretan Guardar, Emitir, ARCA, Enviar, Eliminar, Aceptar, Conciliar ni Cerrar caja. No se llaman los métodos del servidor (son POST). La cuenta es real: emitir un comprobante genera un CAE en ARCA y puede ser irreversible.
- No se cambia ninguna configuración ni se toca "ADHERIRLO".
- El código fuente de Contabilium no va al repo (es público y el código es de ellos). Si hace falta guardar material crudo, va a `local/contabilium-crudo/`, que git ignora. En estos documentos se describe con palabras propias.
- No se copian datos personales de clientes ni de proveedores. Para ejemplos se inventan.
- Las credenciales o claves que aparezcan en pantalla no se copian a ningún lado.

## Mapa de URLs de Contabilium

Las pantallas viejas son ASP.NET: el listado es `x.aspx` y el alta o edición es `xe.aspx`. Cada pantalla carga un script propio que define sus métodos de servidor (`x.aspx/Metodo`).

| Módulo | Listado | Alta o edición | Script |
|---|---|---|---|
| Facturación | `/comprobantes.aspx` | `/comprobantese.aspx` | `/js/views/comprobantes.js` (ruta exacta en el HTML) |
| Cobranzas | `/cobranzas.aspx` | `/cobranzase.aspx` | `cobranzas.js`, `cheques.js` |
| Presupuestos | `/v3/budgets` | `/v3/budgets/addNew`, versión vieja `/presupuestose.aspx` | `presupuestos.js` |
| Abonos | `/Abonos.aspx` | `/Abonose.aspx` | `abonos.js` |
| Productos y servicios | `/conceptos.aspx` | `/conceptose.aspx` | `conceptos.js`, `detalleConcepto.js` |
| Atributos | `/v3/attributes/creation` | | |
| Clientes | `/personas.aspx?tipo=c` | `/personase.aspx?tipo=c` | `personas.js`, `nuevaPersona.js` |
| Órdenes de venta | `/modulos/ventas/ordenesVenta.aspx` | por `Ordenes.nuevo()` en el script | `ordenesVenta.js` |
| Remitos | `/modulos/ventas/remitos.aspx#/remitos` | Angular | `servicioRemitos.js`, `remitos.js`, `remitose.js` |
| Integraciones | `/modulos/ventas/integraciones.aspx` | | `integraciones.js` |
| Órdenes de compra | `/modulos/compras/ordenesCompras.aspx?tipo=p` | `ordenesComprase.aspx?tipo=p` | `ordenesCompras.js`, `detalleItemOrdenCompra.js` |
| Comprobantes de compra | `/modulos/compras/compras.aspx` | `comprase.aspx` | `compras.js` |
| Pagos | `/modulos/compras/pagos.aspx` | `pagose.aspx` | `pagos.js`, `cheques.js` |
| Proveedores | `/personas.aspx?tipo=p` | `/personase.aspx?tipo=p` | `personas.js` |
| Entidades (bancos) | `/modulos/tesoreria/bancos.aspx` | `bancose.aspx` | `bancos.js` |
| Cajas | `/modulos/tesoreria/caja.aspx` | modal | `caja.js` |
| Cheques | `/modulos/tesoreria/cheques.aspx` | `chequese.aspx` | `cheques.js` |
| Movimientos bancarios | `/modulos/reportes/DetalleBancario.aspx` | | `DetalleBancario.js` |
| Movimiento de fondos | `/modulos/tesoreria/MovimientoDeFondos.aspx` | `MovimientoDeFondose.aspx` | `MovimientoDeFondos.js` |
| Depósitos | `/modulos/inventarios/inventarios.aspx` | `inventariose.aspx` | `inventarios.js` |
| Modificación de stock | `/modulos/inventarios/modificacionStock.aspx` | | `modificacionStock.js` |
| Movimientos entre depósitos | `/modulos/inventarios/movimientosDeStock.aspx` | `movimientosDeStocke.aspx` | `movimientosStock.js` |
| Mi cuenta | `/v3/account` | `/modulos/miCuenta/*.aspx`, `/v3/account/currency`, `/v3/account/productFields` | `empresa.js`, `usuariosAdic.js`, `condicionesVentas.js`, `comprobantes.js` (de miCuenta) |
| Contabilidad | bloqueada por el plan (`data-formulario`: plandecuentas, BalanceGeneral, asientosManuales, EstadoResultado) | | |
| Reportes | `/modulos/reportes/*.aspx` | | uno por reporte |

Hay importadores masivos en `/importar.aspx?tipo=...` (clientes, proveedores, rubros, combos, servicios, facturas, compras, movimientos bancarios, stock) y `/v3/bulkImport`.
