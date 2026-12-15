# Auditoría final del sistema (2026-12-15)

Cuatro auditorías de solo lectura (pedidos y stock; integraciones; tienda mayorista y seguridad; catálogo, precios, contabilidad y permisos) más un recorrido en el navegador con cada rol y un barrido de casos borde (parámetros vacíos, enormes, con caracteres raros, fechas imposibles). Todo lo corregido tiene tests en `tests/test_auditoria_*.py`.

## Lo que se encontró y se corrigió

**Errores 500 reales (comprobados en el navegador)**
- Un carácter nulo (`%00`) en cualquier búsqueda rompía 16 pantallas → middleware `StripNullBytesMiddleware`.
- Fechas inválidas en el Libro diario y en reportes → se ignoran o se acotan.
- Filtros con ids no numéricos (`?rubro=abc`, `?vendedor=abc`, `²`) en ventas, compras, tesorería, auditoría y avisos → `apps/core/safe.py`.
- Importes y cantidades enormes o `NaN` en pedidos, presupuestos, remitos, compras, tesorería, precios y asientos → topes y mensajes claros.
- Archivos CSV con campos gigantes o vacíos → error de importación claro.

**Datos que se podían dañar**
- Pedido manual "cobrado" no llegaba a Tesorería.
- Cambiar el depósito por defecto dejaba reservas colgadas.
- Una devolución se podía recibir dos veces e inflaba el stock.
- Aumento masivo de precios borraba los precios promocionales y se podía aplicar dos veces (doble clic).
- Números con punto de miles (`1.500`) se leían como 1,50 en costos, asientos y proveedores.
- Importar un export vacío de Contabilium marcaba TODOS los códigos como faltantes.
- Pedidos duplicados por carrera entre webhook y conciliación (TN y ML).
- Un pedido que fallaba al importarse se perdía para siempre; ahora la corrida queda "OK con errores" y reintenta la misma ventana.
- Un error parcial de ML podía cerrar publicaciones vivas; un listado vacío de TN podía desactivar todo el catálogo.
- Pedido cancelado en el canal después de despachado: ahora avisa a administración en vez de dejar el stock mal en silencio.

**Seguridad**
- Usuarios internos con verificación en dos pasos la salteaban entrando por la tienda o por `/soporte/` → corregido.
- Bloqueo por intentos fallidos con la IP del proxy (bloqueaba a todos) → lee la IP real detrás de Caddy.
- Alguien podía quedarse con la cuenta de un cliente mayorista registrándose con su CUIT → ahora solo se vincula si el email coincide; si no, revisión manual.
- Exportes CSV/Excel con fórmulas inyectadas (`=HYPERLINK…`) → neutralizados.
- Reenvío de código de 2FA y recuperación de contraseña sin límite → límites por minuto/hora.
- Healthcheck de Docker fallaba con redirección a HTTPS, comprobantes sin tope por pedido, cabeceras de seguridad (CSP en modo reporte, Permissions-Policy) → corregido en `deploy/` y `prod.py`.
- Tokens de invitación en el cuerpo de emails viejos → se purgan a diario.

**Integraciones**
- Webhooks con firma no ASCII o cuerpo que no es objeto daban 500 → 403/400.
- Fallas al conectar (respuesta no JSON, falta de secretos) daban 500 → mensajes claros y pantalla "Falta configurar: …" con el nombre exacto de la variable.
- Mensajes de ML reenviados por reintentos automáticos → los POST ya no se reintentan.

## Decisiones de negocio que NO se tomaron solas (quedan para vos)

| # | Tema | Recomendación |
|---|------|---------------|
| 1 | Límite de crédito de la cuenta corriente mayorista existe en la ficha pero no se aplica | Aplicarlo al confirmar el pedido contra saldo + pedido |
| 2 | Un comprobante cualquiera congela la reserva para siempre | Segundo plazo (p. ej. 72 h) y alerta antes de cancelar |
| 3 | Mensajes de registro revelan si un CUIT o email ya existe | Mensaje genérico (cuesta usabilidad) |
| 4 | Cambiar email desde "Mi cuenta" sin pedir contraseña | Pedir contraseña actual y confirmar el email nuevo |
| 5 | `/health` es público | Dejar solo 200/503 sin detalles |
| 6 | Sesión de 2 semanas en un panel con tesorería | ~12 h o corte por inactividad |
| 7 | Anular una compra no revierte el costo promedio | Recalcular excluyendo la compra; definir qué pasa si ya hubo ventas |
| 8 | Fecha de restricción contable: ¿bloquea manuales y borrados? | Definir quién puede saltearla |
| 9 | Stock físico negativo al despachar | Hoy se permite y alerta; confirmar si es intencional |
| 10 | Firma del webhook de Mercado Libre (hoy solo ids públicos) | Token secreto en la URL + lista de IPs de ML |
| 11 | Cobro de pedidos cancelados/entregados se puede editar | Bloquear o exigir motivo |

## Pendiente de validar con una conexión real
- Header de autenticación y `User-Agent` de Tiendanube (ver `checklist-conexion-mercadolibre-tiendanube.md`).
- Todo Mercado Libre sigue probado solo con respuestas simuladas.
