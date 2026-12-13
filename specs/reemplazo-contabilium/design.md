# Design: Reemplazo de Contabilium (módulo M11)

**Status:** En curso (2026-12-10)
**Last updated:** 2026-12-10
**Requirements:** [requirements.md](./requirements.md) · **Tasks:** [tasks.md](./tasks.md)

## 1. Principios de diseño

1. **Un dueño por dato.** `core.DataSource` dice si stock, precio, producto, cliente o factura son de Contabilium o del sistema. Hoy todo es de Contabilium (valor seguro por defecto). Toda pantalla o servicio que edite esos datos consulta `apps.core.sources`: si el dueño es externo, **no escribe** y la pantalla avisa.
   - Stock: `apps.inventory.documents`/`orders` solo actúan si el sistema es el dueño.
   - Precios: `pricing.services.prices_editable()`. Los costos se guardan siempre (Contabilium no los entrega), pero no recalculan precios mientras el precio sea de Contabilium.
   - Clientes: con Contabilium como dueño, la ficha solo edita los datos comerciales internos (vendedor, descuento, plazo, lista, crédito, etiquetas) y no se puede crear un cliente.
2. **Nada se pisa.** Precios, costos y asientos son filas con vigencia o contraasientos; nunca se actualiza una fila cerrada.
3. **Los módulos no se importan entre sí para contabilizar.** Cada módulo publica un `AccountingEvent`; `apps.accounting` no importa modelos de ventas, inventario, mayorista, integraciones, catálogo ni clientes (hay un test que lo exige).
4. **Apagado por defecto y sin fallar.** Con `ACCOUNTING_ENABLED=false`, `post_event` no escribe ni falla. Con el módulo encendido, una cuenta faltante, un asiento descuadrado o un período cerrado dejan el evento en pendientes con una alerta, y la operación de negocio sigue.
5. **Nada escribe en los canales.** Costos, precios, listas y aumentos masivos tocan solo la base del sistema; la escritura a Tiendanube y Mercado Libre sigue detrás del interruptor por canal y `ALLOW_CHANNEL_WRITES` (regla de oro, ADR 0001).

## 2. Mapa de apps

| App | Qué agrega M11 |
|---|---|
| `core` | `CompanySettings` (datos fiscales, redondeos, `price_rounding`), `sources`, `company` |
| `accounts` | roles y permisos por módulo, dos pasos por email, comisión y descuento máximo, restricción por depósito |
| `inventory` | depósitos, ajustes, transferencias, importadores CSV, reservas y consumo por pedido, servicios sin stock |
| `accounting` | plan de cuentas, roles de cuenta, reglas, centros de costo, motor de eventos, asientos, pendientes |
| `pricing` | `VariantCost`, `VariantPricing`, listas automáticas, aumento masivo, promedio ponderado |
| `catalog` | `Rubro` (dos niveles), `Product.kind` y `Product.rubro` |
| `customers` | ficha comercial y fiscal, reglas de documento, consulta de padrón (`padron.py`) |
| `sales` | `SalesDocument.seller`, `SalesLine.unit_cost`, descuento fijo en pedidos manuales |
| `wholesale` | descuento fijo del cliente en catálogo, carrito y checkout (`Context.discount_pct`) |

## 3. Costo y precio (RC-03)

- `VariantCost`: costo sin IVA con `valid_from`, origen (manual, compra, aumento masivo, importación) y usuario.
- `VariantPricing`: rentabilidad % e IVA de la variante. Con rentabilidad y costo, el precio de la lista **MINORISTA** se fija en `(costo × (1 + rent)) × (1 + IVA)`, redondeado al múltiplo de `CompanySettings.price_rounding` (19.400 para costo 10.000, 60 %, 21 %, redondeo 100). Sin costo, la rentabilidad no se aplica sola (compondría el precio en cada guardado).
- `PriceList.base_list` + `auto_pct`: lista automática. `set_price` actualiza en el mismo momento las listas automáticas que cuelgan de la lista modificada. Una lista automática no puede ser base de otra ni de sí misma.
- Promedio ponderado: `weighted_average` y `register_purchase_cost` (lo llamará compras, RC-09, con el físico previo).
- Aumento masivo: `mass_changes` calcula sin escribir y `apply_mass_changes` aplica en una transacción. Pide al menos un filtro; sobre una lista automática no se permite.
- Permisos: `pricing.view_cost`, `pricing.change_pricing`, `pricing.mass_update_prices` (solo Administrador).

## 4. Cliente (RC-03)

- Reglas de documento en `customers.rules.check_document`: Responsable inscripto y IVA no alcanzado solo con CUIT; persona jurídica solo con CUIT; CUIT de 11 dígitos. Se validan en el formulario, no en el modelo, para no romper las importaciones.
- Padrón de ARCA: `customers.padron.lookup`. Sin certificado responde "no disponible" y la ficha se completa a mano. Con certificado, `ARCA_PADRON_BACKEND` apunta a una función `(cuit) -> dict | None`.
- Descuento fijo: se aplica al armar la línea (pedido manual sin precio escrito a mano; catálogo, carrito y checkout mayorista). El vendedor asignado se copia al documento.

## 5. Contabilidad (RC-02)

- `AccountingEvent` (dataclass inmutable): tipo, `source_key`, fecha, componentes, cuentas a sobrescribir por rol, centro de costo, moneda y tercero.
- `PostingRule` define las líneas (lado, rol, componente) de cada uno de los 22 tipos de evento. `AccountRole` enlaza cada rol con una cuenta del plan.
- Reglas del motor: idempotente por `source_key`; diferencias de hasta 0,05 van a la cuenta `redondeo`; el centro de costo se guarda solo en cuentas de resultado; los asientos automáticos no se editan (`JournalEntry.save` y `JournalLine.save` lanzan `ValueError`); `assert_open` rechaza fechas hasta la de restricción.
- Centros de costo: General, Local, Online y Mayorista; Mercado Libre y Tiendanube caen en Online, el mayorista en Mayorista y el mostrador en Local.

## 6. Configuración

| Variable | Para qué | Por defecto |
|---|---|---|
| `ACCOUNTING_ENABLED` | enciende el motor contable | `false` |
| `ARCA_PADRON_BACKEND` | ruta de la función que consulta el padrón de ARCA | vacío (no disponible) |
| `ALLOW_CHANNEL_WRITES` | segunda llave de la regla de oro | `false` |

## 6b. Presupuestos y remitos (RC-04)

- **Presupuesto** (`Quote`, `QuoteLine` en `apps/sales`): modelo propio, no un `SalesDocument`, para no contaminar los listados de pedidos ni sus estados. Precios sin IVA; por línea `neto = cantidad × precio × (1 − bonificación)` e `IVA = neto × alícuota`, redondeados al centavo (Contabilium 5.3). El estado «Vencido» se calcula con `valid_until`, no se guarda.
- **Conversión** (`quotes.convert_to_order`): solo desde «Aprobado», una vez (la fila se bloquea). Crea un pedido del canal `manual` con las mismas líneas; el precio del pedido lleva IVA incluido y el descuento absorbe los centavos de redondeo para que el total sea exactamente el del presupuesto. Recién ahí se reserva stock (señal `order_placed`).
- **Email con PDF**: `OutboundEmail` suma `attachment_name` y `attachment_data` (el PDF viaja con el email en la cola). Plantilla editable `quote_sent`.
- **Remito X** (`DeliveryNote`, `DeliveryNoteLine`): interno, no es comprobante de ARCA (consulta 11.2 del plan: si el contador pide remito electrónico, va con RC-05). Numeración por punto de venta con `DocumentCounter` (fila bloqueada con `select_for_update`; si la transacción se deshace no quedan huecos). Se emite desde un pedido (lo pendiente: `pedido − remitido en remitos vigentes`) o desde un presupuesto. No mueve stock. Se anula, no se borra: el número no se reutiliza. PDF con ORIGINAL y DUPLICADO, sin precios.
- Permisos: `sales.view/add/change/approve_quote`, `sales.view/add/change/void_deliverynote`.

## 6c. Tesorería (RC-11)

- **Cuentas** (`TreasuryAccount`): caja, banco o billetera, siempre en pesos, con saldo inicial a una fecha de corte. Desactivar una cuenta guarda la fecha de baja; no admite movimientos desde ese día y no se puede desactivar si tiene un medio de cobro activo.
- **Movimientos** (`Movement`): libro de solo altas. `save()` rechaza editar y `delete()` rechaza borrar; corregir es revertir con motivo (`reverses`, uno a uno). Importe > 0 (restricción en la base), sin fecha futura ni anterior al saldo inicial. Saldo = inicial + ingresos − egresos.
- **Transferencias** (`FundsTransfer`): dos movimientos en una `transaction.atomic`; origen distinto de destino. Revertir la transferencia revierte las dos patas.
- **Cobros**: `apps.sales.signals.payment_confirmed` y `payment_reverted` los envían `apps/wholesale/payments.py` (transferencia confirmada y efectivo cobrado) y `apps/sales/manual.py` (cobro del pedido manual). `apps/treasury/payments.py` los escucha y, según la regla de «Medios de cobro» (`CollectionRule`: medio → cuenta), crea el ingreso con `source_key = payment:<id>` (idempotente). Sin regla, no pasa nada. Un error de tesorería no frena el cobro: deja un aviso. Los pagos de Tiendanube y Mercado Libre no generan movimiento (se liquidan en las billeteras y entran por extracto).
- **Extracto y conciliación** (`StatementImport`, `StatementLine`): CSV con importes en formato argentino, validado entero; si una fila falla no se graba ninguna y se muestra OK o ERROR por fila. La clave `dedupe_key` (cuenta, fecha, importe, referencia, repetición) evita duplicar al reimportar. Se concilia una línea con un movimiento del mismo importe y signo en la misma cuenta; lo no conciliado queda visible. También se puede crear el movimiento desde la línea (comisiones, impuestos).
- **Contabilidad**: con `ACCOUNTING_ENABLED` apagado no pasa nada; encendido, los movimientos con cuenta contable y contrapartida llaman a `apps.accounting.services.post_event`.
- Permisos: `treasury.view_movement`, `add_movement`, `revert_movement`, `add_fundstransfer`, `manage_accounts`, `view_statementline`, `import_statement`, `reconcile_statement`. Solo el Administrador.
- **Afuera**: cheques (la spec los marca condicionales: solo si Deutsch los usa), turnos y arqueo (RC-12) y punto de venta (RC-12).

## 7. Qué falta conectar

- Ventas, compras y caja todavía **no publican eventos** a `post_event`.
- `register_purchase_cost` espera a RC-09; la factura electrónica espera el certificado (RC-05).
- Combos, filtro por proveedor en el aumento masivo y migración de los 14 rubros de Contabilium.
