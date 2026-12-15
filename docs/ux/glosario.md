# Glosario del panel Deutsch

Fecha: 2026-12-09 (M10-06, DDEV-76). **Estado: borrador para que Deutsch lo revise.** Los términos salen de cómo se llaman las cosas hoy en el panel y en el equipo; si el equipo usa otra palabra, se cambia acá y en `apps/core/navigation.py` (las etiquetas de la barra lateral tienen que coincidir con este glosario: lo verifica `tests/test_lenguaje.py`).

Regla de escritura: «Deutsch» (no DEUTSCH ni deutsch). Voseo rioplatense, directo y cálido, sin dramatizar.

| Término | Qué significa | Dónde se usa |
|---|---|---|
| Hoy | Inicio del panel: lo que te toca hacer según tu rol. | Inicio |
| Pedido | Una venta de cualquier canal (Tiendanube, Mercado Libre, manual o mayorista). | Pedidos |
| Pedido manual | Pedido que carga una persona del equipo (mostrador, WhatsApp, teléfono). | Pedidos › Nuevo pedido manual |
| Histórico | Pedido importado de TiendaQuick: solo se lee; no se prepara ni mueve stock. | Pedidos (filtro «Incluir históricos») |
| Límite (de despacho) | Hora hasta la que hay que despachar el pedido para cumplir con el canal. Se lee en horas («vence en 2 h»). | Pedidos, Hoy, Despacho |
| Vencido | Pedido cuyo límite ya pasó. Es lo único que va en rojo en las listas. | Pedidos, Hoy |
| Siguiente paso | El botón destacado de la ficha: lo que sigue con ese pedido. | Ficha del pedido |
| Cobrado / Pendiente de cobro | Si el pedido ya se pagó, según lo que informa el canal o lo que confirmó el equipo. | Pedidos |
| Preparar | Juntar los productos de uno o varios pedidos. | Preparar |
| Tanda (de picking) | Grupo de pedidos que se juntan juntos, con su hoja impresa. | Tandas |
| Despacho | Entregar los pedidos listos al correo, al expreso o al cliente que retira. | Despacho |
| Expreso | Empresa de transporte que lleva pedidos (lista configurable). | Sistema › Expresos |
| Devolución | Mercadería que vuelve de un pedido. «Esperada» = avisada; «Recibida» = ya llegó. | Devoluciones |
| Reclamo | Reclamo abierto por un comprador en Mercado Libre. Tiene plazo. | Mercado Libre › Reclamos |
| Mayorista | Cliente que compra en la tienda mayorista (`/mayorista/`) con su cuenta aprobada. | Mayoristas |
| Aprobar / Rechazar | Decidir si un cliente que se registró puede comprar. El rechazo pide motivo. | Mayoristas › Clientes |
| Faltante | Producto de un pedido mayorista que no se pudo juntar. | Pedidos mayoristas |
| Saldo a favor | Plata del cliente que queda para su próxima compra. | Mayoristas |
| Cuenta corriente | Forma de pago: el cliente paga después, con límite. | Mayoristas |
| Aviso | Notificación del sistema. Tiene nivel: **Crítico**, **Atención** o **Informativo**. | Campana, Avisos |
| Crítico | Pasó algo que no puede esperar (plata o plazo en juego). Único nivel en rojo. | Avisos |
| Atención | Hay que hacer algo hoy, pero no es urgente. Ámbar. | Avisos |
| Informativo | Una novedad; no hace falta actuar. Azul. | Avisos |
| Integración | Conexión con un canal (Tiendanube, Mercado Libre, Contabilium). | Sistema › Integraciones |
| Contabilium | Sistema de facturación y de stock y precios. **Manda él**: este panel nunca escribe stock, precios ni facturas. | Todo el panel |
| SKU | Código de un producto en el catálogo. | Catálogo, Pedidos |
| Tienda mayorista | La tienda propia para clientes mayoristas. | Mayoristas |
| Presupuesto | Oferta de precios a un cliente, con validez. No reserva stock: al convertirlo nace un pedido. Estados: Borrador, Enviado, Aprobado, Rechazado, Convertido (y Vencido cuando pasó la fecha). | Presupuestos |
| Remito | Comprobante interno «X» de entrega, sin precios, con numeración propia por punto de venta. No mueve stock ni vale como factura. | Remitos, Pedidos |
| Tesorería | Dónde está la plata del negocio: cajas, bancos y billeteras, con sus movimientos y saldos. | Tesorería |
| Caja / Banco / Billetera | Tipos de cuenta de tesorería: efectivo del local, cuenta bancaria, Mercado Pago o Pago Nube. Tienen saldo inicial y moneda en pesos. | Cajas y bancos |
| Movimiento de caja o banco | Ingreso o egreso en una cuenta. No se edita ni se borra: se revierte con un contramovimiento y su motivo. | Movimientos de caja y banco |
| Transferencia entre cuentas | Pasar plata de una cuenta a otra, lo que Contabilium llama movimiento de fondos (por ejemplo, del efectivo del local al banco). Deja un egreso en el origen y un ingreso en el destino. | Transferencias entre cuentas |
| Medio de cobro | Qué cuenta recibe cada forma de cobro (efectivo, transferencia, Mercado Pago). Al confirmar un cobro en esos medios, el ingreso se carga solo. | Medios de cobro |
| Extracto | Lista de movimientos que baja del banco (CSV). Se importa para compararla con lo que cargó el sistema. | Extractos bancarios |
| Conciliar | Marcar que un movimiento del sistema es el mismo que una línea del extracto del banco. | Conciliación bancaria |
| Proveedor | A quién le comprás. Tiene sus propios datos (CUIT, condición de IVA, plazo de pago) y **no se mezcla con los clientes**. Su saldo sale de los comprobantes de compra y del saldo inicial. | Proveedores |
| Comprobante de compra | La factura, nota de crédito o nota de débito que te da un proveedor. Los tipos que se ofrecen (A, B, C, E u Otro) dependen de tu condición de IVA y de la del proveedor. Una compra con efectos no se edita: se anula. | Compras |
| Compra con productos | Comprobante cargado con líneas de productos: suma stock (si el sistema maneja el stock) y actualiza el costo. | Compras |
| Descuento global proporcional | Descuento del comprobante que se reparte **proporcional** entre las alícuotas de IVA (ej.: gravado 21 % $100.000 + 10,5 % $50.000 con descuento $10.000 da IVA $24.500). **Difiere de Contabilium**, que lo reparte en partes iguales. Decisión del dueño del sistema. | Compras |
| Acumulable y cascada | Dos formas de sumar los descuentos D1, D2 y D3 de una línea: acumulable los suma (10 + 5 + 2 = 17 %); en cascada los aplica uno tras otro (16,21 %). | Compras |
| Saldo del proveedor | Lo que le debés: saldo inicial + facturas y notas de débito − notas de crédito, en pesos al tipo de cambio de cada compra. Los pagos se cargan con RC-10. | Proveedores |
| Orden de compra | Pedido a un proveedor. No mueve stock ni saldo. Estados: Pendiente, Recibida parcial, Recibida y Cancelada (se calculan según lo recibido). | Órdenes de compra |

## Etiquetas de la barra lateral (deben coincidir con `navigation.py`)

Hoy · Pedidos · Preparación y envío · Mercado Libre · Catálogo y stock · Mayoristas · Contabilidad · Tesorería · Compras · Reportes · Sistema.
Grupos nuevos: Tiendanube, Soporte KEI (solo equipo de KEI Software).

Ítems: Inicio, Pedidos, Devoluciones, Presupuestos, Remitos, Preparar, Tandas de picking, Despacho, Preguntas, Mensajes, Reclamos, Salud de publicaciones, Pedidos de Mercado Libre, Respuestas guardadas, Conexión de Mercado Libre, Pedidos de Tiendanube, Stock y precios en la tienda, Conexión y sincronización, Plataforma y rendimiento, Usuarios de todos los roles, Catálogo, Depósitos, Ajustes de stock, Transferencias de stock, Etiquetas QR, Productos sin vincular, Stock y precios por canal, Calidad de datos, Rubros, Costos y rentabilidad, Listas de precios, Aumento masivo, Ficha de clientes, Clientes, Invitaciones y solicitudes, Tienda (configuración), Reportes, Integraciones, Usuarios y permisos, Auditoría, Expresos (transportes), Datos de la empresa, Libro diario, Plan de cuentas, Asientos pendientes, Centros de costo, Fechas de cierre, Cajas y bancos, Movimientos de caja y banco, Transferencias entre cuentas, Saldos de liquidez, Extractos bancarios, Conciliación bancaria, Medios de cobro, Conceptos de tesorería, Proveedores, Compras, Órdenes de compra, Historial de compras, Categorías de compra, Métricas de uso, Sistema de diseño.

## Pendiente de Deutsch

- Revisar y aprobar el glosario (criterio de aceptación de DDEV-76).
- Confirmar si el equipo dice «tanda» o «hoja de picking», y «límite» o «fecha de despacho».
