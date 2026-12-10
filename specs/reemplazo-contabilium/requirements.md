# Requirements: Reemplazo de Contabilium (módulo M11)

**Status:** En curso (2026-12-10) · RC-01, RC-02, RC-03 y RC-13 implementados; el resto en Backlog
**Last updated:** 2026-12-10
**Tickets:** DDEV-99 a DDEV-115 (RC-01 a RC-17) en Plane, módulo "M11 · Reemplazo de Contabilium"
**Origen:** ingeniería inversa de la cuenta real de Contabilium, en [`docs/contabilium/`](../../docs/contabilium/README.md). El alcance y los criterios completos de cada ticket están en la sección 12 del documento de origen; el orden y las decisiones, en [`plan-de-implementacion.md`](../../docs/contabilium/plan-de-implementacion.md).

## Summary

Reemplazar de a poco las funciones de Contabilium que Deutsch usa: facturación, circuito comercial, cobranzas, compras, tesorería, inventario y contabilidad. Cada pieza se construye dentro de este sistema, queda **apagada o sin efecto sobre los canales** hasta que Deutsch decida pasar ese dato al sistema, y no rompe la regla de oro.

## Goals

- Que cada dato tenga **un solo dueño** (Contabilium o el sistema) y que el sistema nunca edite lo que no es suyo (ver `apps/core/sources.py`).
- Cubrir lo que Deutsch usa de Contabilium con el mismo cálculo (los ejemplos numéricos de los documentos son tests).
- Dejar rastro: auditoría de cada cambio y movimientos que se revierten, no se editan.

## Non-goals

- Replicar lo que Deutsch no usa (despacho de aduana, portal externo de Contabilium, campos descriptivos genéricos, cuentas contables por producto).
- Multimoneda y retenciones automáticas (RC-17): solo si Deutsch resulta ser agente de retención o hace operaciones en dólares.
- Escribir stock o precios en Tiendanube o Mercado Libre: eso es RC-14 y no se ejecuta sin el OK explícito del dueño del negocio.

## Alcance implementado

### RC-01 · Empresa, usuarios y permisos (DDEV-99)
- Datos fiscales de la empresa, logo y parámetros en una fila única (`core.CompanySettings`), leídos con `apps.core.company.get_company()`.
- Permisos por módulo asignados a los roles; comisión y descuento máximo por usuario; restricción de usuarios a depósitos.
- Verificación en dos pasos por email para el Administrador.
- Pendiente: caja y punto de venta (nacen con RC-11 y RC-05).

### RC-13 · Inventario (DDEV-111)
- Depósitos, ajustes de stock (reemplazar o modificar), transferencias entre depósitos con remito en PDF, importación por CSV con vista previa y todo-o-nada.
- Reservas y consumo de stock por pedido y reingreso por devoluciones.
- **Solo actúa si el stock es del sistema** (`DataSource` "stock"); con Contabilium como dueño, las pantallas avisan y los servicios no escriben.

### RC-02 · Núcleo contable (DDEV-100)
- Plan de cuentas modelo (07 §5.9), cuentas por rol, 22 tipos de evento con sus reglas de asiento y 4 centros de costo.
- Motor `post_event` / `reverse_event` / `reprocess` idempotente, con asientos que no se editan y se revierten; pendientes con alerta.
- Asientos manuales, fecha de restricción de carga y cierre de ejercicio.
- Pantallas en `/contabilidad/`. **Apagado** (`ACCOUNTING_ENABLED=false`) hasta que el contador valide el plan.

### RC-03 · Catálogo comercial y ficha del cliente (DDEV-101)
- Costo por variante con historial y promedio ponderado; precio por costo + rentabilidad + IVA con redondeo configurable; listas automáticas; aumento masivo con vista previa y auditoría.
- Rubros y subrubros, tipo producto o servicio (el servicio no mueve stock).
- Costo del momento en cada línea de venta (`SalesLine.unit_cost`).
- Ficha del cliente: IVA no alcanzado, personería, email de facturación, código, descuento fijo, plazo, vendedor y etiquetas; descuento fijo en pedidos manuales y en la tienda mayorista; vendedor en los pedidos.
- Los datos que Contabilium todavía posee (precios, datos fiscales y alta de clientes) se muestran bloqueados con un aviso.

## Preguntas abiertas que siguen sin respuesta

1. ¿Deutsch es agente de retención o de percepción? (define si existe RC-17)
2. ¿El contador aprueba el plan de cuentas modelo y qué costo usa para valuar el inventario? (activar RC-02)
3. ¿Usan combos? (RC-03 opcional)
4. Certificado de ARCA para el sistema nuevo (RC-05 y la consulta de padrón de RC-03).
5. Fecha del corte para que el sistema sea dueño del stock y OK explícito (RC-14).
