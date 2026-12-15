# Estrategia de avisos: niveles, dueños y reglas de color

Fecha: 2026-12-09 (M10-09, DDEV-82). Base: `propuesta-front.md` §8. **La tabla de tipos es un borrador para que Deutsch la apruebe**; se cambia desde la administración de tipos de aviso (nivel, dueño, acción esperada, email) o con una migración.

## Tres niveles

| Nivel | Cuándo | Color + ícono + texto | Campana |
|---|---|---|---|
| **Crítico** | Algo ya falló o vence ahora, con plata o plazo en juego. | Rojo `#A3221A`, triángulo, «Crítico». | Suma y se pone roja. |
| **Atención** | Hay que hacer algo hoy, sin urgencia. | Ámbar `#7A4D00`, exclamación, «Atención». | Suma, en neutro. |
| **Informativo** | Una novedad, no hay que actuar. | Azul `#00659F`, «i», «Informativo». | **No suma.** |

Reglas: el **rojo** es solo para lo crítico y lo vencido; los **contadores de trabajo** (preguntas, mensajes, reclamos en el menú) son neutros, nunca rojos; «Cancelado» es gris. Cada nivel se muestra con **ícono + texto + color** (WCAG 1.4.1, no depende solo del color) y, lo crítico, además por la campana (dos canales). **Sin sonido** por defecto; si el equipo lo pide, se agrega como opción por usuario.

## Agrupación y medición

- En el centro de avisos (`/avisos/`) lo sin leer se agrupa por tipo («8 avisos: Reclamo nuevo…»), del nivel más grave al menos.
- «Ver» abre el aviso, lo marca leído y registra que se actuó (`acted_at`). El **reporte mensual** (`/avisos/reporte/`, solo administración) muestra por tipo: avisos, enviados, leídos, en cuántos se actuó, tasa de acción y leídos sin actuar. Si un tipo casi no se acciona, se baja de nivel o se saca (revisión mensual).

## Tipos de aviso: nivel, dueño y acción esperada

| Código | Nivel | Dueño | Acción esperada |
|---|---|---|---|
| ml.claim_opened | Crítico | Ventas | Responder el reclamo nuevo. |
| ml.claim_due | Crítico | Ventas | Responder el reclamo antes de que venza. |
| ml.question_unanswered_long | Crítico | Ventas | Responder la pregunta. |
| orders.flex_due | Crítico | Depósito | Despachar el pedido antes del límite. |
| integration.disconnected | Crítico | Administrador | Reconectar el canal desde Integraciones. |
| integration.event_failed | Crítico | Administrador | Reprocesar el evento o avisar a Maico. |
| integration.write_failed | Crítico | Administrador | Actualizar el pedido a mano en el canal. |
| orders.out_of_stock | Crítico | Administrador | Revisar el stock y avisar al cliente si no se puede cumplir. |
| backup.failed | Crítico | Administrador | Revisar el backup y volver a correrlo hoy. |
| catalog.unknown_sku | Atención | Ventas | Vincular el SKU en Catálogo › Sin vincular. |
| orders.manual_pending | Atención | Ventas | Cobrar y facturar el pedido. |
| wholesale.registration_new | Atención | Administrador | Aprobar o rechazar al cliente. |
| wholesale.receipt_uploaded | Atención | Administrador | Confirmar el pago del pedido. |
| wholesale.shortage_reported | Atención | Administrador | Resolver el faltante (saldo a favor o reintegro). |
| wholesale.contabilium_correction | Atención | Administrador | Corregir el pedido en Contabilium. |
| wholesale.order_expired | Atención | Administrador | Avisar al cliente si hace falta. |
| wholesale.email_failed | Atención | Administrador | Revisar el email y reenviarlo. |
| returns.received_adjust_stock | Atención | Administrador | Ajustar el stock en Contabilium y marcar la devolución. |
| orders.cancelled_in_progress | Atención | Administrador | Devolver a la estantería lo que ya estaba separado. |
| accounting.entry_pending | Atención | Administrador | Configurar la cuenta que falta y reprocesar en Contabilidad › Pendientes. |
| treasury.collection_failed | Atención | Administrador | Revisar la cuenta del medio de cobro en Tesorería › Medios de cobro y cargar el ingreso a mano. |
| purchasing.void_with_sales | Atención | Administrador | Revisar el costo del producto: se anuló una compra y ya había ventas con ese costo. |
| wholesale.receipt_unreviewed | Atención | Administrador | Revisar el comprobante del pedido mayorista antes de que se cancele solo. |
| privacy.data_request | Atención | Administrador | Responder el pedido dentro del plazo legal. |
| integration.sync_stale | Atención | Administrador | Revisar que el canal esté sincronizando. |
| orders.new | Informativo | Depósito | Ninguna: el pedido aparece en Preparar. |
| wholesale.data_change_requested | Informativo | Administrador | Revisar cuando haya tiempo. |

**Cambios respecto de antes** (para que Deutsch los apruebe): «Pregunta sin responder hace mucho» pasa de Atención a **Crítico** (decisión del 2026-11-21: preguntas sin responder en ML son críticas); «Comprobante subido» y «Nuevo registro mayorista» pasan de Informativo a **Atención**, porque piden una acción. **«Pago rechazado»** figura como crítico en la propuesta pero hoy no hay un tipo de aviso para eso: queda pendiente definir de qué canal sale.

**Compras (RC-09):** no crea avisos propios. Si el asiento de una compra no se puede publicar (falta una cuenta contable), la compra se guarda igual y se reutiliza `accounting.entry_pending`; la pantalla de la compra lo avisa con un mensaje.
