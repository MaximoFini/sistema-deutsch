# Métricas de uso del panel (M10-01, DDEV-68)

Fecha: 2026-11-21. Pantalla: **Sistema › Métricas de uso** (`/metricas/`), solo Administrador (permiso `core.view_usage_metrics`).

## Qué se registra

| Evento | Cuándo | Qué se guarda |
|---|---|---|
| Pantalla abierta (`page`) | GET de una pantalla del panel que respondió 200 | pantalla (clave del registro de navegación), rol, diseño (v1/v2), ms en el servidor |
| Búsqueda global (`search`) | cada búsqueda de 2+ letras | largo de lo buscado, cantidad de resultados, ms |
| Formulario con errores (`form_error`) | un POST que vuelve a mostrar el formulario con errores | nombre del formulario y de los campos con error |
| Error del sistema (`server_error`) | respuesta 5xx | pantalla y código |

No se registran los fragmentos que se refrescan solos (campana, contadores de Mercado Libre), los pedidos HTMX, la tienda mayorista ni los usuarios sin sesión.

## Qué NO se guarda (privacidad)

- Quién fue (ni usuario, ni email, ni IP): solo el **rol**.
- El texto buscado, los valores cargados en formularios, contraseñas, datos de clientes, URLs con números de pedido.

## Avisos

La tasa de lectura de los avisos sale de `alerts.AlertReceipt` (ya existía): recibidos, leídos y leídos dentro de las 24 h, por tipo y nivel. **Limitación:** el sistema sabe si un aviso se leyó, no si llevó a una acción; «acción dentro de 24 h» queda como faltante.

## Retención, acceso y apagado

- Se guarda **180 días** (`USAGE_RETENTION_DAYS`) y una tarea diaria (`core.tasks.purge_usage_events`, 04:17) borra lo más viejo.
- Lo ve solo el rol Administrador.
- Se apaga con `USAGE_METRICS_ENABLED=False` en el `.env`: el panel sigue igual y la pantalla avisa que está apagado. Si el registro falla (por ejemplo, la base no responde), la pantalla del usuario sigue funcionando y el error queda en el log.

Retención y acceso los decidió el equipo técnico el 21/11/2026; la aprobación de Deutsch quedó cancelada por ahora junto con el resto de lo que dependía de ellos (ver `linea-de-base.md`).
