# ADR 0002 — Cómo se reemplaza Contabilium dentro del sistema

- **Estado:** Aceptado (2026-12-10) · las decisiones marcadas como "reversible" se pueden cambiar sin rehacer el módulo
- **Tickets:** DDEV-99 a DDEV-115 (módulo M11)
- **Detalle:** [`specs/reemplazo-contabilium/design.md`](../../specs/reemplazo-contabilium/design.md) y [`docs/contabilium/plan-de-implementacion.md`](../contabilium/plan-de-implementacion.md)

## Contexto

El ADR 0001 dejó a Contabilium como dueño de stock, precios y facturación y previó que el sistema lo reemplazara más adelante. Se relevó la cuenta real de Contabilium (docs 01 a 08) y se definieron 17 tickets. Hay que construirlos sin interrumpir la operación, sin contar nada dos veces y sin tocar los canales antes de tiempo.

## Decisión

1. **Dueño por tipo de dato.** Se usa `core.DataSource` (stock, precio, producto, cliente, factura). Cada módulo nuevo consulta `apps.core.sources` antes de escribir. Por defecto, todo es de Contabilium. Cambiar de dueño es una decisión explícita y auditada.
2. **Los módulos nuevos nacen apagados o inertes.** La contabilidad se enciende con `ACCOUNTING_ENABLED`; inventario, precios y datos fiscales de clientes solo escriben si el sistema es el dueño. Los costos, la ficha comercial del cliente y los rubros no tienen dueño externo y funcionan desde el primer día.
3. **Contabilidad por eventos** (`post_event`): cada módulo publica un evento y un único motor arma el asiento con reglas configurables. Los asientos no se editan: se revierten con un contraasiento. Si algo no se puede contabilizar, la operación de negocio sigue y el evento queda en pendientes con una alerta (reversible: pasar a bloquear la operación).
4. **Costo promedio ponderado** por variante, con historial, y costo del momento en cada línea de venta (reversible: otro criterio de valuación que pida el contador).
5. **Stock: reservar al entrar el pedido y consumir al despachar.** La factura no mueve stock.
6. **Solo pesos** en la primera versión; las operaciones en dólares y las retenciones automáticas quedan en RC-17, condicional.
7. **La regla de oro no cambia** hasta RC-14, que requiere el OK explícito del dueño del negocio.
8. **Sin dependencias circulares:** `apps.accounting` no importa modelos de otras apps de negocio. Se comprueba con un test.

## Consecuencias

- Se puede entregar por tickets y mostrar cada uno aunque Contabilium siga operando.
- Hay que mantener las pantallas honestas: cuando un dato todavía es de Contabilium, la pantalla lo dice y bloquea lo que no puede escribir.
- Activar la contabilidad exige antes conectar ventas, compras y caja a `post_event` y que el contador valide el plan de cuentas.
- Cada ticket nuevo debe sumar sus tests (los ejemplos numéricos de los documentos son los casos de prueba) y actualizar `specs/reemplazo-contabilium/`.
