# Plan de implementación: reemplazo de Contabilium

Sale de los ocho documentos de esta carpeta, relevados el 2026-12-09. Cada ticket remite a la sección 12 del documento de origen, que tiene el alcance y los criterios de aceptación completos. En Plane, el módulo es **"M11 · Reemplazo de Contabilium"** del proyecto DDEV.

## 1. Decisiones transversales

Los documentos proponían cosas distintas en estos puntos. Las decisiones de abajo son mías, son reversibles y van marcadas para que las confirmes.

| Tema | Decisión | Por qué | Fuente |
|---|---|---|---|
| Costo de la mercadería | Costo promedio ponderado por variante, que se actualiza en cada compra. Cada línea de venta guarda el costo del momento. | Es lo que pide la contabilidad (costo de lo vendido) y da rentabilidad real por fecha. Contabilium usa el último costo, que distorsiona el margen. | 02 §12.3, 04 §11.2, 07 CONT-3, 08 §11.1 |
| Cuándo se descuenta el stock | Se reserva cuando entra el pedido y se consume cuando se despacha. La factura no mueve stock. | El stock del sistema coincide con lo que hay en el estante. Contabilium lo descuenta al facturar. | 06 §11 P2 |
| Cuándo se factura una venta online | Cuando el pago queda confirmado, en forma automática. | Plazo de emisión de ARCA, y Mercado Libre pide la factura en la venta. | 01 §11.2 |
| Contabilidad | Un motor único (`post_event`): cada módulo avisa sus operaciones y el motor arma el asiento según reglas configurables. Queda apagado (`ACCOUNTING_ENABLED`) hasta que el contador valide el plan de cuentas. | Los módulos no dependen de que la contabilidad esté terminada, y nada se frena por una cuenta sin configurar. | 07 §5.2, §8 |
| Moneda | Solo pesos en la primera versión. Los dólares, con tipo de cambio y diferencia de cambio, van en un ticket aparte, solo si hace falta. | No hay señales de operaciones en dólares, y la multimoneda complica todos los módulos. | 03 §11.5, 04 §11.6, 07 P15 |
| Corrección de movimientos | En caja, banco, recibos y asientos no se borra ni se edita nada cerrado: se revierte con un contramovimiento y su motivo. | Deja rastro de auditoría y simplifica la conciliación. | 05 §12 T1, 07 CONT-1 |
| Transición | Cada operación se carga en un solo sistema. Mientras Contabilium siga siendo dueño del stock, las compras se registran acá sin mover stock. | Para no contar dos veces. | 04 §11.9, 06 P9 |
| Regla de oro (el sistema no escribe stock ni precios en los canales) | **Sigue vigente.** Recién cambia con RC-14, y ese ticket no se ejecuta sin tu OK explícito. | Es una decisión tuya y la más riesgosa de todo el plan. | 06 §9, INV-4 |

## 2. Tickets

Tamaños: S hasta 2 días de trabajo de agentes, M de 3 a 5, L de 1 a 2 semanas, XL más de 2 semanas.

| Ticket | Contenido | Origen | Tamaño | Depende de | Reemplaza |
|---|---|---|---|---|---|
| RC-01 Empresa, usuarios y permisos | Datos fiscales de la empresa, logo, parámetros, permisos nuevos por módulo, comisión y descuento máximo por usuario, restricción por depósito, caja y punto de venta, verificación en dos pasos para Administrador | 08 T1, T2 | L | | |
| RC-02 Núcleo contable y centros de costo | Plan de cuentas, motor de eventos, asientos manuales, reproceso, pendientes, centros de costo, fecha de restricción de carga | 07 CONT-1, CONT-2 | XL | RC-01 | |
| RC-03 Catálogo comercial y ficha del cliente | Costo promedio ponderado con historial, rentabilidad, listas automáticas, aumentos masivos, rubros, productos y servicios, combos (si se usan), ficha fiscal del cliente con padrón de ARCA, vendedor asignado y descuento fijo | 02 12.3–12.5, 07 CONT-3 (costo) | L | RC-01 | |
| RC-04 Presupuestos y remitos | Presupuesto con estados, PDF y email, y conversión a pedido. Remito numerado sin precios, generado desde pedido, presupuesto o transferencia | 02 12.1, 12.2 | L | RC-03 | |
| RC-05 Facturación electrónica con ARCA | WSAA y WSFEv1, puntos de venta, factura A y B desde un pedido, reglas por condición de IVA, recuperación ante cortes, homologación y producción | 01 F-1 | XL | RC-01, certificado de ARCA | F-02 |
| RC-06 Comprobante, facturación automática y notas de crédito | PDF con QR y transparencia fiscal, email, facturación automática al cobrar ventas de TN y ML, nota de crédito y de débito, devoluciones con NC | 01 F-2, F-3 | L | RC-05 | |
| RC-07 Cobranzas y cuenta corriente de clientes | Recibos con imputación parcial, varias formas de cobro, retenciones sufridas, saldo a favor, cuenta corriente, saldos de clientes, unificación con el saldo de la tienda mayorista | 03 T1, T2 | L | RC-06, RC-11 | F-03 |
| RC-08 Gestión de deuda | Pendientes por antigüedad, cobro masivo, recibo en PDF, avisos de vencimiento, cobranza automática por condición de venta | 03 T3, T4, T5 | M | RC-07 | |
| RC-09 Compras, proveedores y órdenes de compra | Proveedores, comprobantes de compra con alícuotas y percepciones, compras con productos que suben stock y actualizan costo, órdenes de compra | 04 T1, T2, T4 | L | RC-03, RC-13 | F-04 |
| RC-10 Pagos a proveedores | Pagos con imputación, formas de pago, retenciones manuales, cuenta corriente de proveedores, cuentas a pagar con pago masivo | 04 T3 | L | RC-09, RC-11 | |
| RC-11 Tesorería | Cajas, bancos y billeteras, movimientos, transferencias, cobros que impactan en tesorería, importación de extracto y conciliación, cheques (si se usan) | 05 T1, T2, T4, T6 | L | RC-01 | F-05 (parte) |
| RC-12 Caja del local y punto de venta | Turnos con apertura, cierre a ciegas y diferencia de caja. Punto de venta web con lector de códigos, cobro mixto y factura B | 05 T3, T5 | XL | RC-11, RC-06, RC-13 | F-07 |
| RC-13 Inventario | Depósitos, ajustes (reemplazar y modificar), transferencias con remito, CSV masivos, reservas y consumo por pedidos, compras y devoluciones, stock futuro | 06 INV-1, INV-2 | L | | |
| RC-14 El sistema, dueño del stock | Vínculo canal ↔ depósito, colchón por canal, publicación de stock a TN y ML con reintentos, conciliación diaria y corte con ensayo. **Necesita tu OK explícito.** | 06 INV-4 | XL | RC-13, RC-09 | F-01 |
| RC-15 Reportes de productos y gestión | Stock, mínimo, kardex, reservas, rentabilidad por producto y por venta (con comisión y envío de ML), cuentas corrientes, compras, pagos, turnos, liquidez, comparativo mensual, ingresos y egresos por centro de costo, avisos nuevos | 06 INV-3, 08 T3, T4, T5 | L | RC-07, RC-10, RC-11, RC-13 | |
| RC-16 Libros y estados contables | Libro diario y mayor, balance de sumas y saldos, balance general, estado de resultados, exportación para el contador, cierre de ejercicio | 07 CONT-3 (asientos), CONT-4 | L | RC-02 y los módulos que publican eventos | |
| RC-17 Retenciones, percepciones y multimoneda (condicional) | Retenciones automáticas de Ganancias (RG 830) e IIBB (ARBA, AGIP), percepciones en facturas, FCE MiPyME, operaciones en dólares con diferencia de cambio | 04 T5, 01 (postergados), 07 CONT-5, 03 T5 (parte) | XL | RC-05, RC-10 | |

Los tickets F-06 (impuestos y exportaciones para el contador) y F-08 (migración final y baja de Contabilium) siguen como están. F-08 pasa a depender de todo este módulo.

## 3. Orden y paralelismo

```mermaid
flowchart LR
  RC01[RC-01 Empresa y permisos] --> RC02[RC-02 Núcleo contable]
  RC01 --> RC03[RC-03 Catálogo y cliente]
  RC01 --> RC05[RC-05 ARCA]
  RC01 --> RC11[RC-11 Tesorería]
  RC13[RC-13 Inventario] --> RC09
  RC03 --> RC04[RC-04 Presupuestos y remitos]
  RC03 --> RC09[RC-09 Compras]
  RC05 --> RC06[RC-06 Comprobante y NC]
  RC06 --> RC07[RC-07 Cobranzas]
  RC11 --> RC07
  RC07 --> RC08[RC-08 Gestión de deuda]
  RC09 --> RC10[RC-10 Pagos]
  RC11 --> RC10
  RC11 --> RC12[RC-12 Caja y POS]
  RC06 --> RC12
  RC13 --> RC14[RC-14 Dueño del stock]
  RC09 --> RC14
  RC02 --> RC16[RC-16 Libros y estados]
  RC07 --> RC15[RC-15 Reportes]
  RC10 --> RC15
  RC05 -.condicional.-> RC17[RC-17 Retenciones y multimoneda]
  RC10 -.-> RC17
```

| Ola | Tickets en paralelo | Calendario estimado |
|---|---|---|
| 1 | RC-01, RC-13 y, apenas termine RC-01: RC-02, RC-03, RC-11 | semanas 1 y 2 |
| 2 | RC-05 (si ya está el certificado), RC-04, RC-09 | semanas 3 y 4 |
| 3 | RC-06, RC-07, RC-10 | semanas 5 y 6 |
| 4 | RC-08, RC-12, RC-15, RC-16 y RC-14 (con tu OK) | semanas 7 a 9 |

Con agentes en paralelo, el cuello de botella no es escribir código. Son la cadena RC-05 → RC-06 → RC-07, que depende del certificado de ARCA, y las respuestas del contador. La estimación de 6 a 9 semanas se mantiene. Si Deutsch no es agente de retención (hoy figura que no), RC-17 no se hace.

Cada ticket sigue el flujo de siempre: specs en `specs/<modulo>/` (requisitos, diseño, tareas), implementación por subagente, verificación, auditoría y tu OK antes del siguiente.

## 4. Preguntas abiertas, por prioridad

**Bloquean el arranque de su ticket:**

1. **¿Quién factura hoy?** *Respondida (2026-12-09): factura el contador desde Tienda Manager (Manager to Go).* Falta definir el punto de venta y la numeración del sistema nuevo (RC-05).
2. **Certificado de ARCA** para homologación y producción. *Respondida (2026-12-09): no hay certificado para el sistema nuevo.* Lo genera Deutsch o el contador con clave fiscal; bloquea RC-05 y la consulta de padrón de RC-03.
3. **¿Deutsch es agente de retención o de percepción** (Ganancias, IIBB, IVA)? Hoy figura que no. *Sin confirmar (2026-12-09): hay que preguntarle al contador.* Define si RC-17 existe.
4. **Contador:** ¿lleva los libros en su sistema y solo necesita exportaciones? ¿Aprueba el plan de cuentas modelo (07 §5.9)? ¿Registra ML por el bruto o por el neto? ¿Qué costo usa para valuar el inventario? ¿Desde qué fecha arrancamos? (RC-02, RC-16)
5. **El local:** ¿vende al público en mostrador o solo cobra pedidos mayoristas? ¿Cómo factura hoy? ¿Cuántas cajas tiene? (RC-12) *Respondida en parte (2026-12-09): vende poco al público y está pasando a ser solo online; RC-12 baja de prioridad.*
6. **El sistema dueño del stock:** ¿cuándo se hace el corte? (RC-14) *Aprobado en principio (2026-12-09), pero falta la fecha y el OK explícito antes de ejecutar RC-14.*

**Con recomendación tomada, se pueden corregir después:**

7. Descontar stock al despachar (§1).
8. Facturar las ventas online al confirmarse el pago (§1).
9. ¿Hay operaciones en dólares? Si no hay, todo en pesos.
10. ¿Reciben o emiten cheques? Si son pocos, se registran como "Otro".
11. ¿El remito tiene que ser fiscal (COT de ARBA) o alcanza uno interno? Se recomienda uno interno.
12. ¿Usan presupuestos, combos u órdenes de compra? En la cuenta no hay ninguno: se hacen simples.
13. ¿Se pagan comisiones a vendedores? Si no, no se hace el reporte.
14. ¿Cuántos depósitos físicos hay? Se recomienda empezar con el local y ML Full aparte.
15. ¿Qué clientes tienen cuenta corriente y con qué saldos? Se migra un saldo inicial por cliente, no el historial.

El detalle de cada pregunta está en la sección 11 de cada documento.

## 5. Lo que no se replica

Ventas por cliente (se fusiona con Ranking), Tracking de horas, Compras por destino, alertas por importe, empresas adicionales, factura M, talonario preimpreso, emitir B a un Responsable Inscripto y los reportes impositivos (van en F-06). Los motivos están en la sección 10 de cada documento.

## 6. Cuidados que surgieron en el relevamiento

- La cuenta de Contabilium es la real. Emitir un comprobante genera un CAE en ARCA. Las pruebas van en el entorno de homologación de ARCA, nunca en esa cuenta.
- En Contabilium, `datosGenerales.aspx/eliminarFoto` borra el logo de la empresa con un simple GET. No hay que llamarlo nunca. Revisé que el logo siga en su lugar el 2026-12-09.
- La ayuda pública (ayuda.contabilium.com) bloquea la descarga automática (403). Lo que sale de ahí está marcado [ayuda] o [inferido].

## 5. Estado de avance (2026-12-10)

| Ticket | Estado | Qué falta |
|---|---|---|
| RC-01 Empresa, usuarios y permisos (DDEV-99) | Hecho | Caja y punto de venta (nacen con RC-11 y RC-05) |
| RC-13 Inventario (DDEV-111) | Hecho | Nada propio; solo actúa si el sistema es dueño del stock |
| RC-02 Núcleo contable (DDEV-100) | Hecho, apagado | Conectar ventas, compras y caja a `post_event`; validar el plan con el contador |
| RC-03 Catálogo y ficha del cliente (DDEV-101) | Hecho | Padrón real (certificado), combos, 14 rubros de Contabilium, filtro por proveedor (hecho en RC-09) |
| RC-04 Presupuestos y remitos (DDEV-102) | Hecho | Remito desde una transferencia entre depósitos; factura al convertir (llega con RC-05); remito electrónico si el contador lo pide |
| RC-11 Tesorería (DDEV-109) | Hecho | Cheques (solo si Deutsch los usa), turnos y arqueo de caja (RC-12), cargar cuentas reales y saldos iniciales; los pagos de TN y ML no generan movimiento (entran por extracto) |
| RC-09 Compras y proveedores (DDEV-107) | Hecho | Pagos y cuenta corriente con imputación (RC-10), retenciones (RC-17), regla contable de NC de compra, confirmar uso de órdenes de compra |
| RC-05 y siguientes | Backlog | Todo |

El detalle técnico vive en [`specs/reemplazo-contabilium/`](../../specs/reemplazo-contabilium/design.md) y la decisión de fondo en [ADR 0002](../adr/0002-reemplazo-de-contabilium.md). Nada de esto está commiteado todavía.
