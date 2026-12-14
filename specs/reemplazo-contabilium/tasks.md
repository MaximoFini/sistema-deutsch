# Tasks: Reemplazo de Contabilium (módulo M11)

**Status:** En curso (2026-12-10)
**Last updated:** 2026-12-10
**Design:** [design.md](./design.md)

El detalle de cada ticket (alcance y criterios) está en `docs/contabilium/` sección 12 y en Plane (DDEV-99 a DDEV-115).

## Ola 1

- [x] **RC-01 · Empresa, usuarios y permisos** (DDEV-99) — falta caja y punto de venta (RC-11 y RC-05)
- [x] **RC-13 · Inventario** (DDEV-111)
- [x] **RC-02 · Núcleo contable y centros de costo** (DDEV-100) — falta conectar ventas, compras y caja, y la validación del contador
- [x] **RC-03 · Catálogo comercial y ficha del cliente** (DDEV-101) — falta padrón real, combos y los 14 rubros de Contabilium
- [x] **RC-11 · Tesorería** (DDEV-109) — falta cheques (solo si se usan), turnos y arqueo (RC-12) y que Deutsch cargue sus cuentas y saldos iniciales

## Ola 2

- [ ] **RC-05 · Facturación electrónica con ARCA** (DDEV-103) — necesita certificado
- [x] **RC-04 · Presupuestos y remitos** (DDEV-102) — falta remito desde transferencias y factura al convertir (RC-05)
- [x] **RC-09 · Compras, proveedores y órdenes de compra** (DDEV-107) — falta la regla contable de notas de crédito de compra, que Deutsch confirme las órdenes de compra y los pagos (RC-10)

## Ola 3

- [ ] **RC-06 · Comprobante, facturación automática y notas de crédito** (DDEV-104)
- [ ] **RC-07 · Cobranzas y cuenta corriente** (DDEV-105)
- [ ] **RC-10 · Pagos a proveedores** (DDEV-108)

## Ola 4

- [ ] **RC-08 · Gestión de deuda** (DDEV-106)
- [ ] **RC-12 · Caja del local y punto de venta** (DDEV-110)
- [ ] **RC-15 · Reportes de productos y gestión** (DDEV-113)
- [ ] **RC-16 · Libros y estados contables** (DDEV-114)
- [ ] **RC-14 · El sistema, dueño del stock** (DDEV-112) — **necesita OK explícito**
- [ ] **RC-17 · Retenciones, percepciones y multimoneda** (DDEV-115) — condicional
