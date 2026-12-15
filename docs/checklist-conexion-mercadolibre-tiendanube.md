# Checklist de conexión: Mercado Libre y Tiendanube

**Fecha:** 2026-12-15 · **Tipo:** documentación (no se tocó código, no se llamó a ninguna API real, no se usaron credenciales).
**Complementa:** `docs/runbooks/mercadolibre-app.md`, `docs/runbooks/tiendanube-app.md` y `docs/evaluacion-apis-mercadolibre-tiendanube.md` (de ahí salen las citas de fuente y la lista de "A VERIFICAR").

## Cómo leerlo

- **(A)** lo que tienen que hacer Deutsch o el dueño de la cuenta (cosas que solo ellos pueden hacer, porque hay que iniciar sesión con la cuenta o aceptar términos).
- **(B)** lo que hace Kei (variables de entorno, orden, pruebas, qué mirar).
- **(C)** qué se puede probar hoy sin credenciales.
- **(D)** riesgos y cómo volver atrás.
- Nada de lo que sigue se probó contra una cuenta real. Lo no confirmado figura como **A VERIFICAR**.
- **Dominio:** los runbooks usan `https://panel.deutsch.com.ar`. La auditoría menciona `mayoristas.deutsch.com.ar` y que **todavía no hay servidor contratado** (DDEV-3). En todo este documento `<DOMINIO-DEL-PANEL>` es el dominio HTTPS definitivo del panel. **A VERIFICAR** cuál queda.

## Variables comunes (para las dos plataformas)

| Variable | Para qué sirve | Obligatoria |
|---|---|---|
| `FIELD_ENCRYPTION_KEY` | Clave Fernet con la que se cifran los tokens guardados en la base. Sin ella no se pueden guardar credenciales (hay un chequeo de arranque en `apps/integrations/checks.py`). Si se pierde, hay que reconectar los canales. | Sí |
| `SECRET_KEY` | Clave de Django. | Sí |
| `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` | Tienen que incluir `<DOMINIO-DEL-PANEL>` o el callback y los webhooks se rechazan. | Sí en producción |
| `DATABASE_URL` | Base de datos Postgres. | Sí |
| `ALLOW_CHANNEL_WRITES` | Primera llave de la regla de oro. **Dejar en `false`.** Con `false`, el sistema no escribe stock ni precios a ningún canal aunque alguien prenda el interruptor del panel. | No (por defecto `false`) |
| `SENTRY_DSN` y `ENVIRONMENT_NAME` | Errores y nombre del entorno. | Recomendada |
| Worker de tareas | `uv run python manage.py procrastinate worker`. Sin el worker no entran pedidos, no se renueva el token de ML ni se procesan webhooks. | Sí |

---

# 1. TIENDANUBE

## 1.A. Lo que tiene que hacer Deutsch o el dueño de la cuenta

Una persona con la cuenta de socio de Kei en Partners (aceptar términos) y el dueño de la tienda de Deutsch (autorizar la app).

| # | Paso | Dato exacto |
|---|---|---|
| 1 | Entrar al portal de socios: <https://partners.tiendanube.com>. | Cuenta de socio de Kei. |
| 2 | **Aplicaciones, Crear aplicación.** Es una **app nueva**, distinta de la que se usó en la migración. | Nombre: `Sistema Deutsch`. Tipo: aplicación para una tienda (no para publicar en la tienda de apps). Email de contacto: soporte de Kei. |
| 3 | Cargar la **URL de redirección** (callback de OAuth). | `https://<DOMINIO-DEL-PANEL>/integraciones/tiendanube/callback/` (la ruta sale de `apps/integrations/adapters/tiendanube/urls.py`, montada en `config/urls.py`). Tiene que ser **personalizada**: la doc advierte no dejar la URL por defecto de Partners (`partners.tiendanube.com/applications/authentication/{app_id}`) porque pide login de socio y no manda el `code`. El runbook sugiere `http://localhost:8000/integraciones/tiendanube/callback/` para probar en la PC; si Partners lo acepta: **A VERIFICAR**. |
| 4 | Marcar los **permisos (scopes)**. | `read_products` (lectura de productos; **no** `write_products` por ahora), `write_orders` (pedidos; implica `read_orders`), `read_customers` y `write_fulfillment_orders` (órdenes de envío). Son los que espera `EXPECTED_SCOPES` en `adapters/tiendanube/oauth.py`. Si se marca `write_products`, el sistema conecta igual pero avisa "más permisos de los necesarios". **Para el módulo M12 (publicar stock y precio) hará falta `write_products` y volver a autorizar.** Los nombres exactos que muestra el portal: **A VERIFICAR** (la doc mezcla "permiso" y "scope"). |
| 5 | Cargar los **webhooks de privacidad (obligatorios)**. | `https://<DOMINIO-DEL-PANEL>/hooks/tiendanube/privacy/store_redact/`<br>`https://<DOMINIO-DEL-PANEL>/hooks/tiendanube/privacy/customers_redact/`<br>`https://<DOMINIO-DEL-PANEL>/hooks/tiendanube/privacy/customers_data_request/`<br>(rutas de `config/urls.py` y `PRIVACY_KINDS`). Tienen que ser **HTTPS**: la doc no acepta `localhost` ni dominios de tiendanube o nuvemshop. |
| 6 | Webhooks de pedidos y productos. | **No se cargan a mano.** El sistema los registra solo al conectar si existe `TN_WEBHOOKS_BASE_URL`. Quedan apuntando a `<TN_WEBHOOKS_BASE_URL>/hooks/tiendanube/`. Eventos que registra: `order/created`, `order/updated`, `order/paid`, `order/packed`, `order/fulfilled`, `order/cancelled`, `order/edited`, `order/voided`, `product/created`, `product/updated`, `product/deleted` y `app/uninstalled`. |
| 7 | Pasarle a Kei, **por un canal privado** (nunca Plane, chat de grupo ni repo): **App ID** y **Client secret**. | Los muestra la app recién creada. |
| 8 | **Autorizar la app en la tienda** de Deutsch (id de tienda 8434848 según el runbook). | Iniciar sesión como dueño o administrador de la tienda y aceptar. El código de autorización **vence a los 5 minutos**. |
| 9 | Confirmar la **cantidad de ubicaciones (depósitos)** de la tienda. | Si hay más de una, publicar stock exige `location_id` (importa para M12). **A VERIFICAR.** |
| 10 | Si algún día se usa la Labels API de Envío Nube: confirmar el **plan** de la tienda. | La Labels API solo anda en planes Next, Evolution o Scale (403 en el resto). Fuente: [Labels API](https://dev.nuvemshop.com.br/en/docs/developer-tools/label). |

Revisión o aprobación de la app por parte de Tiendanube para una app de una sola tienda: **A VERIFICAR** con Partners (la doc revisada no lo detalla).

## 1.B. Lo que hace Kei

### Variables de entorno (nombre y para qué sirve; sin valores)

| Variable | Para qué sirve | Obligatoria |
|---|---|---|
| `TN_APP_ID` | App ID de la app de Partners. Arma la URL de autorización `https://www.tiendanube.com/apps/{app_id}/authorize`. | Sí |
| `TN_CLIENT_SECRET` | Client secret. Se usa para pedir el token y para **verificar la firma HMAC de los webhooks** (incluidos los de privacidad). | Sí |
| `TN_USER_AGENT` | Texto del header `User-Agent` de **todos** los pedidos. La doc exige "nombre de la aplicación y link o email" (ejemplo oficial `Awesome app (awesome@app.com)`); sin el header, 400. **Formato a usar: `Sistema Deutsch (email-de-soporte-de-Kei)`.** El valor por defecto del código (`Sistema Deutsch`) **no lleva contacto**: hay que cargar la variable. | Sí en la práctica |
| `TN_WEBHOOKS_BASE_URL` | URL pública HTTPS del servidor, sin barra final de más. Si está vacía, **no se registran webhooks** y los pedidos entran por consulta cada N minutos. Cuando se carga, al conectar se hacen `POST /webhooks` (eso **escribe en la configuración de la tienda**). | No (vacía = modo consulta) |
| `TN_API_VERSION` | Versión de la API. Por defecto `2025-03`. | No |
| `TN_ORDERS_RECONCILE_MINUTES` | Cada cuántos minutos se consultan pedidos (por defecto 5). Es la vía principal sin webhooks y la red de seguridad con ellos. | No |
| `TN_INITIAL_ORDER_DAYS` | Días de pedidos que se importan al conectar (por defecto 30). | No |
| `TN_ADMIN_ORDER_URL` | Plantilla del enlace al pedido en el admin de Tiendanube, con `{id}`. Ejemplo: `https://TIENDA.mitiendanube.com/admin/orders/{id}`. | No |
| `STOCK_FEED_CHANNEL` | Canal de referencia para el feed de stock (por defecto `tiendanube`). | No |

### Header de autenticación (resultado de la verificación)

- La documentación oficial de la API 2025-03 usa **`Authorization: Bearer ACCESS_TOKEN`** ([intro](https://tiendanube.github.io/api-documentation/intro) y [primeros pasos en nuvemshop.dev](https://nuvemshop.dev/en-US/api/getting-started)).
- El formato `Authentication: bearer` (con "bearer" en minúscula) corresponde a la **documentación antigua** (v1) según un resumen de búsqueda; no pude abrir esa página.
- `apps/integrations/adapters/tiendanube/client.py` manda `Authorization: Bearer`. **Es correcto para 2025-03. No se corrigió nada.**
- Si en la primera conexión real aparece un 401 "invalid access token", probar el otro formato. Que 2025-03 todavía acepte el viejo: **A VERIFICAR**.
- **User-Agent:** formato `Nombre (email)` o `Nombre (link)`. Lo exige la doc en cada pedido ([intro](https://tiendanube.github.io/api-documentation/intro)). Si TN rechaza un UA sin contacto: **A VERIFICAR**. El `exchange_code` del token también manda `TN_USER_AGENT`.

### Orden recomendado para conectar

1. Servidor con HTTPS, dominio, `FIELD_ENCRYPTION_KEY`, `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` listos, y worker corriendo. (Sin servidor se puede probar en la PC, pero ver "Qué probar sin credenciales" y el riesgo de dos entornos en 1.D.)
2. **Primera conexión de prueba con `TN_WEBHOOKS_BASE_URL` vacía.** Así no se escribe nada en la tienda al conectar y el modo es "consulta".
3. Cargar `TN_APP_ID`, `TN_CLIENT_SECRET` y `TN_USER_AGENT`; reiniciar servidor y worker.
4. En `/integraciones/`, tarjeta Tiendanube, **Conectar Tiendanube** (necesita un usuario con el permiso `integrations.manage_connection`). Autoriza el dueño de la tienda.
5. Revisar la pantalla (ver "Qué mirar"). Arrancan solos: importación del catálogo y de los pedidos de 30 días.
6. Revisar que el catálogo se vinculó por SKU y que los pedidos aparecen en **Tiendanube, Pedidos**.
7. Recién entonces, **cargar `TN_WEBHOOKS_BASE_URL`** y reconectar (o correr el registro) para crear los webhooks de pedido y producto. Verificar que llegan eventos y que no hay "fallidos".
8. Cargar los 3 webhooks de privacidad en Partners (si no se hizo antes) y probarlos.
9. Despacho: probar con **un pedido de prueba** (ver abajo).

### Cómo probar con una cuenta real sin escribir en el canal

Lo que el sistema **puede escribir** en Tiendanube (todo lo demás es lectura):

| Escritura | Cuándo ocurre | Cómo evitarla en la prueba |
|---|---|---|
| `POST /webhooks` | Solo al conectar y solo si `TN_WEBHOOKS_BASE_URL` no está vacía. | Dejarla vacía en la primera conexión. |
| Estado de fulfillment order y tracking (`PATCH` y `POST .../tracking-events`) | Cuando alguien toca **Listo, Despachado, Entregado** en un pedido de Tiendanube desde la pantalla de Despacho (`fulfillment.py`). | **No tocar esos botones sobre pedidos reales de clientes.** Para probar el circuito, hacer un pedido de prueba propio en la tienda y marcarlo a propósito. |
| `PATCH /products/stock-price` | Nunca mientras `ALLOW_CHANNEL_WRITES=false` y el interruptor del panel esté apagado. Queda auditado como `integration.write_blocked`. | Dejar la llave en `false` y los interruptores apagados (la pantalla los muestra). |

Verificaciones de solo lectura que valen como prueba: importar catálogo, importar pedidos, comparar 3 pedidos y 3 productos contra el admin de Tiendanube (totales, SKU, estado de pago y envío), revisar permisos concedidos.

### Qué mirar en `/integraciones/`

- Semáforo de la tarjeta Tiendanube: **Funciona / Revisar / No funciona** y el texto "Qué hacer".
- "Tienda **N** conectada · permisos: ..." (debe ser la tienda 8434848). Si dice "Falta configurar: TN_APP_ID, TN_CLIENT_SECRET", falta una variable o no se reinició.
- Avisos amarillos al conectar: "Faltan permisos en la app" (falta alguno de `EXPECTED_SCOPES`), "más permisos de los necesarios" (se marcó `write_products`), "tienda DISTINTA" (se conectó otra tienda) y el aviso de webhooks (`mode`: `polling`, `webhooks` o `error`).
- "Credenciales: cargadas".
- Contadores de eventos: pendientes, **fallidos** (botón **Reprocesar fallidos**), hechos en 24 h.
- Última sincronización correcta y última fallida. Si pasó más de 1 hora sin sincronizar, la tarjeta marca "no se sincroniza hace más de 1 hora".
- Interruptores de escritura de stock y de precio: **apagados**.

## 1.C. Qué se puede probar hoy sin credenciales

No se ejecutó nada de esto en esta investigación; es lo que el repo permite según su estructura.

| Prueba | Cómo | Qué demuestra |
|---|---|---|
| Suite automática con Tiendanube simulado | `uv run pytest` (hay `tests/test_integrations.py`, `tests/test_auditoria_integraciones.py`, `tests/test_punta_a_punta.py` y otros). | Lógica de OAuth, paginación, webhooks y despacho **contra respuestas de ejemplo**, no contra la API real. |
| Pantalla de estado sin variables | Abrir `/integraciones/` con `TN_APP_ID` vacío. | Muestra "Falta configurar: ..." con los **nombres** de variables que faltan. |
| Datos de ensayo del circuito completo | `uv run python manage.py seed_demo_launch --yes` en una base de ensayo (nunca producción). | Pedidos de Tiendanube de ensayo (Envío Nube, retiro pagado, retiro sin pagar) que no tienen vínculo con la tienda real. |
| Firma de webhooks | Firmar localmente un cuerpo con el secreto de test y mandarlo a `/hooks/tiendanube/` y a `/hooks/tiendanube/privacy/<tipo>/`. | Que el endpoint rechaza lo no firmado y acepta lo firmado. **No** valida si el formato real es hex o base64 (el código acepta ambos). |
| Cifrado de credenciales | `manage.py check` con y sin `FIELD_ENCRYPTION_KEY`. | Que el chequeo de arranque funciona. |

**Lo que está solo simulado y falta validar contra la API real (Tiendanube):** formato de la firma HMAC (hex o base64); que el listado vacío responde 404 con "Last page is 0" (el cliente lo trata como lista vacía); estados y tipos de fulfillment orders (`shipping.type` = `pickup`); campos reales de la orden (comprador, envío, medios de pago); cuerpos de los webhooks de privacidad; comportamiento de `Authorization: Bearer`; que la importación de 30 días respeta el tope de 10.000 resultados por consulta; que Envío Nube se comporta como se asume (spike DDEV-14 pendiente).

## 1.D. Riesgos y cómo volver atrás

| Riesgo | Detalle | Qué hacer |
|---|---|---|
| **El token anterior se invalida al conectar otra vez** | La doc dice que el access token deja de servir cuando se obtiene uno nuevo. Si Kei conecta desde la PC y después desde producción (o al revés), **uno de los dos entornos se queda sin token**. | Conectar **una sola vez** y en un solo entorno por tienda. Dejar anotado cuál es. |
| Se conecta una tienda equivocada | El sistema avisa ("tienda DISTINTA") y emite una alerta, pero no lo bloquea. | Reconectar con la tienda correcta desde Integraciones. |
| Webhooks quedan registrados en la tienda | El sistema los crea pero **no hay código que los borre**. Si se apaga el servidor, TN reintenta hasta 16 veces en 48 horas y después deja de mandar. | Borrarlos desde la API de webhooks o pedirle a Tiendanube (**A VERIFICAR** si el admin de la tienda permite verlos y borrarlos). |
| Escritura accidental de despacho | Tocar Despacho sobre un pedido real cambia el estado que ve el cliente. | Capacitar al depósito: no usar esos botones hasta terminar la prueba. Si se hizo, corregir el estado en el admin de Tiendanube. |
| Escritura de stock o precio | Bloqueada por dos llaves. | Mantener `ALLOW_CHANNEL_WRITES=false` y los interruptores apagados. |
| Firma hex contra base64 | Si no coincide con ninguna, todo webhook da 403. | El sistema sigue andando por consulta cada 5 minutos; revisar el evento fallido. |
| Servidor sin HTTPS | Tiendanube no acepta webhooks sin HTTPS. | No registrar webhooks hasta tener el certificado. |

**Cómo desconectar:**
1. Desde Tiendanube: desinstalar la app en la tienda. Llega `app/uninstalled`, el sistema borra la credencial y avisa. Si no hay webhooks, la credencial sigue guardada pero el token ya no sirve (las consultas fallan y la tarjeta pasa a "No funciona").
2. Desde el sistema: **no hay botón de Desconectar** en `/integraciones/`. Se borra la credencial desde el admin de soporte (`/soporte/`, Credencial de canal; solo superusuarios).
3. Importante: borrar la credencial **no borra lo importado** (productos, pedidos, clientes). Los datos importados se conservan.

---

# 2. MERCADO LIBRE

## 2.A. Lo que tiene que hacer Deutsch o el dueño de la cuenta

Dos personas distintas: Kei crea la app y **el dueño de la cuenta vendedora de Deutsch** autoriza iniciando sesión con esa cuenta (no una personal).

| # | Paso | Dato exacto |
|---|---|---|
| 1 | Entrar a <https://developers.mercadolibre.com.ar>, **Mis aplicaciones, Crear nueva aplicación**. | Nombre: `Sistema Deutsch`. Descripción: centro de pedidos interno de Deutsch. |
| 2 | Cargar la **URI de redirect** (callback de OAuth). | `https://<DOMINIO-DEL-PANEL>/integraciones/mercadolibre/callback/` (ruta de `apps/integrations/adapters/mercadolibre/urls.py`). Tiene que ser **HTTPS**, **coincidir exacto** con `ML_REDIRECT_URI` y no llevar datos variables. **Modo sin servidor:** una URL HTTPS cualquiera que controle Kei (el runbook sugiere `https://keisoftware.com.ar/ml-callback`); después se pega la URL completa en el campo "Pegá la URL de vuelta" de la tarjeta. |
| 3 | Marcar **permisos**. | El runbook dice "lectura, escritura y `offline_access`" (offline_access hace que el token se renueve solo). ML ahora organiza los permisos en **permisos funcionales** (por flujo de negocio, cada uno en lectura, escritura u offline). Los que corresponden a lo que usa el sistema: pedidos (ventas), envíos y etiquetas, preguntas y respuestas, mensajería postventa, reclamos y devoluciones, datos de usuario y publicaciones (lectura), facturación (datos del comprador) y catálogo (guía de talles). **Nombres exactos de los permisos funcionales y cuáles hacen falta para escribir preguntas y mensajes: A VERIFICAR.** Si aparece un 403 "At least one policy returned UNAUTHORIZED", falta activar el permiso funcional. |
| 4 | **Tópicos de notificaciones** (se pueden cargar ahora o después, ver el aviso). | `orders_v2`, `shipments`, `questions`, `messages`, `claims`, `items`. Que `claims` exista con ese nombre en el portal: **A VERIFICAR**. |
| 5 | **URL de notificaciones** (callback). | `https://<DOMINIO-DEL-PANEL>/hooks/mercadolibre/<ML_WEBHOOK_TOKEN>/` (HTTPS). El token es un secreto en la URL: generarlo con `python -c "import secrets;print(secrets.token_urlsafe(32))"`, guardarlo en la variable de entorno `ML_WEBHOOK_TOKEN` del servidor y armar la URL con ese valor. Sin `ML_WEBHOOK_TOKEN` (o con la ruta vieja sin token) el endpoint responde 403, y la pantalla de integraciones avisa "Falta configurar: ML_WEBHOOK_TOKEN". No pegar el token en Plane ni en chats. La lista de IPs de Mercado Libre no se usa para autenticar. **Cargarla recién después de conectar** (ver 2.D): antes de conectar no hay credencial y el endpoint responde 403. Debe responder 200 en menos de 500 ms (el sistema guarda y responde enseguida). |
| 6 | Pasarle a Kei, **por un canal privado**: **App ID** y **Secret Key**. | Nunca en Plane, en chat de grupo ni en el repo. |
| 7 | **Autorizar** la app con la cuenta vendedora de Deutsch. | Iniciar sesión con **esa** cuenta y aceptar. El código vence en pocos minutos. |
| 8 | Confirmar si la cuenta usa **stock multiorigen / depósitos** y el modelo de **User Products**. | Importa para escribir stock a ML en el futuro. **A VERIFICAR.** |
| 9 | Si se quiere usar pagos o conciliación de Mercado Pago: ver si hace falta una **app aparte de Mercado Pago**. | Una página de ML dice que desde el **30/08/2026** las apps de Mercado Libre y de Mercado Pago deben estar separadas. **A VERIFICAR** antes de pedir cualquier permiso de Mercado Pago. |

**Certificación:** para una integración **propia** (in-house) no se identificó ninguna certificación obligatoria; el Developer Partner Program es para terceros que venden la integración (**A VERIFICAR** que no aplique a Deutsch).

## 2.B. Lo que hace Kei

### Variables de entorno (nombre y para qué sirve; sin valores)

| Variable | Para qué sirve | Obligatoria |
|---|---|---|
| `ML_APP_ID` | App ID. También sirve para **validar los webhooks**: se descartan los que traen otro `application_id`. | Sí |
| `ML_CLIENT_SECRET` | Secret Key. Se usa para pedir y renovar el token. | Sí |
| `ML_REDIRECT_URI` | La misma URI de redirect cargada en la app de ML. Si no coincide **exactamente**, ML rechaza la autorización. | Sí |
| `ML_SITE` | Sitio de Mercado Libre (por defecto `MLA`, Argentina). Se usa en mensajería postventa. | No |
| `ML_POLL_MINUTES` | Cada cuántos minutos se consultan ventas, preguntas y mensajes sin webhooks (por defecto 5). Envíos y reclamos abiertos se consultan cada 15 minutos (fijo en el código). | No |
| `ML_INITIAL_ORDER_DAYS` | Días de ventas que se importan al conectar (por defecto 30). | No |
| `ML_LABEL_FORMAT` | `pdf` o `zpl2` para la etiqueta de envío. Cambiar a `zpl2` si la impresora es Zebra (se confirma con la impresora térmica). | No |
| `ML_QUESTION_WARNING_HOURS` | Horas sin responder una pregunta para marcarla en rojo y avisar (12). | No |
| `ML_QUESTION_ALERT_MAX_AGE_DAYS` | Solo se avisa por preguntas de los últimos N días (3). | No |
| `ML_CLAIM_WARNING_HOURS` | Avisos antes del plazo de un reclamo, en horas separadas por coma (`24,4`). | No |
| `ML_HEALTH_MIN_SCORE` | Puntaje de salud de ML por debajo del cual la publicación es "calidad baja" (0 a 1, por defecto 0,7). **Depende del campo `health`, ver 2.C.** | No |
| `ML_LISTING_EDIT_URL` | Plantilla del enlace a editar la publicación, con `{id}`. **A confirmar con la cuenta real.** | No |
| `ML_CLAIM_URL` | Plantilla del enlace al detalle de la venta o reclamo, con `{order_id}`. **A confirmar con la cuenta real.** | No |
| `ML_SIZE_CHART_TTL_HOURS` | Horas de vigencia de la guía de talles guardada (24). | No |
| `REPORTS_ML_FEES_BATCH` | Ventas de ML por tanda al completar comisiones y costo de envío (50). | No |

Sin dominio ni servidor, el runbook prevé el modo "pegar la URL": ver 2.A paso 2.

### Orden recomendado para conectar

1. Tener cerrada la conexión de Tiendanube (o al menos el servidor, `FIELD_ENCRYPTION_KEY` y el worker funcionando).
2. Cargar `ML_APP_ID`, `ML_CLIENT_SECRET` y `ML_REDIRECT_URI`; reiniciar servidor y worker.
3. **Dejar sin cargar la URL de notificaciones** en la app de ML. Con el worker corriendo, el sistema consulta cada 5 minutos: alcanza para la primera prueba.
4. En `/integraciones/`, tarjeta Mercado Libre, **Conectar Mercado Libre**. Autoriza el dueño de la cuenta. Con servidor, vuelve solo; sin servidor, pegar la URL completa y tocar **Terminar conexión**.
5. Arrancan solos: importación de publicaciones y de ventas de 30 días. Revisar la pantalla.
6. Validar de a una cosa (ver "Cómo probar"): publicaciones, ventas, envío y etiqueta, preguntas, mensajes, reclamos, salud.
7. Con todo lo anterior bien, **cargar la URL de notificaciones y los tópicos** en la app de ML. Verificar que llegan, que se responde rápido y que no hay "fallidos".
8. Recién después, planear stock y precio (regla de oro, módulo M12 y siguientes).

### Cómo probar con una cuenta real sin escribir en el canal

Lo que el sistema **puede escribir** en Mercado Libre:

| Escritura | Cuándo ocurre | Cómo evitarla en la prueba |
|---|---|---|
| Responder una pregunta (`POST /answers`) | Cuando un usuario toca responder en **Preguntas**. | No responder preguntas reales durante la prueba, o responder una pregunta de un usuario de prueba. |
| Enviar un mensaje postventa (`POST /messages/...`) y subir adjuntos | Cuando un usuario envía desde **Mensajes**. | Igual que arriba. Máximo 350 caracteres, solo latin1. |
| Renovar el token (`POST /oauth/token`) | Automático cada 30 minutos si faltan menos de 60 minutos. | No es escritura de negocio, pero **ver riesgo de dos entornos** en 2.D. |
| Crear un usuario de prueba | Solo si alguien corre `manage.py ml_test_user`. | Es opcional; ML permite hasta 10 usuarios de prueba por cuenta y no tiene sandbox. |
| `PUT /items` (stock o precio) | Nunca con `ALLOW_CHANNEL_WRITES=false` y el interruptor apagado. | Mantener la llave en `false`. |

Importaciones, conciliaciones, lectura de etiquetas (`GET /shipment_labels`), de costos de envío, de reclamos y de salud son **solo lectura**.

Si se quiere el máximo de seguridad: pedir a ML un permiso de **solo lectura** para la primera prueba. Hoy el sistema usa escritura para responder preguntas y mensajes, así que después habría que **volver a autorizar** con escritura. Si ML permite ambos niveles en la misma app: **A VERIFICAR**.

Con **usuarios de prueba** (`manage.py ml_test_user`): sirven para probar el circuito de autorización sin tocar la cuenta real, pero no tienen ventas reales, así que no validan etiquetas, Flex ni reclamos.

### Qué mirar en `/integraciones/`

- Semáforo de la tarjeta Mercado Libre: Funciona / Revisar / No funciona.
- "Vendedor **N** conectado · el token vence **fecha y hora** (se renueva solo)". El worker revisa cada 30 minutos y renueva cuando faltan menos de 60; si la hora de vencimiento ya pasó y no se movió, el worker no está renovando.
- "Falta configurar: ML_APP_ID, ML_CLIENT_SECRET, ML_REDIRECT_URI, ML_WEBHOOK_TOKEN" si falta alguna.
- Aviso "se conectó una cuenta de vendedor DISTINTA" (alerta, no bloquea).
- Contadores de eventos y **fallidos** (**Reprocesar fallidos**), última sincronización correcta y fallida, tarjeta marcada si pasó más de 1 hora sin sincronizar.
- Botones **Importar publicaciones** e **Importar ventas (30 días)**.
- Interruptores de escritura: **apagados**.
- Fuera de esa pantalla: el menú **Mercado Libre** (Preguntas, Mensajes, Reclamos, Salud de publicaciones, Pedidos de Mercado Libre, Respuestas guardadas) y sus contadores.

## 2.C. Qué se puede probar hoy sin credenciales, y qué está solo simulado

### Qué se puede probar sin credenciales

| Prueba | Cómo | Qué demuestra |
|---|---|---|
| Suite automática con Mercado Libre simulado | `uv run pytest` (`tests/test_mercadolibre.py`, `tests/test_operacion_ml.py`, `tests/test_punta_a_punta.py`, `tests/ml_samples.py` con respuestas de ejemplo). | Lógica de importación, renovación atómica del token, paginación y bandejas **contra datos de ejemplo recortados a los campos que el sistema usa**. |
| Pantalla de estado sin variables | `/integraciones/` con `ML_APP_ID` vacío. | Lista de variables que faltan. |
| Datos de ensayo | `uv run python manage.py seed_demo_launch --yes` (base de ensayo). | Cuatro pedidos de ML de ensayo (Flex por vencer, Flex que vence mañana, Full, Flex entregado para devolución). |
| Validación de webhooks | Mandar un JSON con `application_id` y `user_id` a `/hooks/mercadolibre/<token>/` en un entorno de test. | Que se descarta lo que no es de nuestra app y vendedor. |

### Piezas de Mercado Libre que están SOLO SIMULADAS y faltan validar contra la API real

**Ningún componente de Mercado Libre corrió nunca contra la API real.** Las marcadas "suposición" no tienen respaldo en la documentación:

| Pieza | Archivo | Qué se supone | Cómo validar |
|---|---|---|---|
| **Palabras clave de bloqueo de mensajes** | `apps/conversations/labels.py` (`MESSAGE_BLOCK_REASONS`) | **Suposición.** Busca palabras ("mediation", "claim", "limit", "closed", "block"...) en el cuerpo del error. El texto real del error de ML no se vio nunca. Si no coincide, se muestra el texto genérico "Mercado Libre no permite enviar este mensaje ahora". | Provocar un bloqueo real (mensaje con reclamo abierto, conversación cerrada) y anotar el cuerpo del error. |
| **Tipos, etapas y motivos de reclamo** | `labels.py` (`CLAIM_TYPES`, `CLAIM_STAGES`, `CLAIM_REASONS`, `CLAIM_REASON_PREFIXES`) | **Suposición.** `CLAIM_REASONS` está **vacío** y los prefijos (PNR, PDD, CS) son de memoria. El archivo mismo dice "el texto exacto se confirma con la cuenta real". | Ver reclamos reales y completar la tabla. |
| **Estados de devolución** | `labels.py` (`RETURN_STATUSES`) | **Suposición.** | Ver una devolución real (`/post-purchase/v2/claims/{id}/returns`). |
| **Razones de salud de publicaciones** | `labels.py` (`HEALTH_REASONS`), `conversations/health.py` | **Suposición** de `sub_status`, `tags` y códigos de advertencia. Además depende del campo `health` de `/items`, y ML anuncia que `/health` se reemplaza por `/performance`. | Mirar una publicación real y migrar si hace falta. |
| **Enlaces a ML** | `ML_LISTING_EDIT_URL`, `ML_CLAIM_URL` | Marcadas en `.env.example` "a confirmar con la cuenta real". | Abrir cada enlace con la cuenta real. |
| Plazo Flex, SLA y estados de envío | `shipments.py` (`/shipments/{id}/sla`, header `x-format-new`) | Campos y subestados de Flex sin respaldo en la doc revisada. | Con un envío Flex real. |
| Costo del envío para el vendedor | `shipments.py` (`/shipments/{id}/costs`, `senders[].cost`) | Estructura de la respuesta supuesta. | Comparar contra el detalle de la venta en ML. |
| Comisión por unidad | `orders.py` (`sale_fee`) | Que `sale_fee` es por unidad y que el neto coincide con lo liquidado (M7, DDEV-41). | Comparar con el reporte de ML. |
| Datos fiscales del comprador | `billing.py` (`/orders/{id}/billing_info`) | Endpoint que según la búsqueda es el **viejo**; el nuevo es `/orders/billing-info/{site}/{id}`. | Con una venta con factura. |
| Guía de talles | `health.py` (`/catalog/charts/{id}`) | Estructura supuesta. | Con una publicación con guía. |
| Mensajería | `messages.py` (`/messages/unread`, `/messages/packs/...`, `tag=post_sale`) | Estructura de `resource` y de los mensajes. Límite de 350 caracteres y latin1: dato de la doc. | Con una conversación real. |
| Reclamos | `claims.py` (`/post-purchase/v1/claims/search`, `status=opened`) | Filtros y estructura. | Con un reclamo real. |
| Notificaciones | `adapter.py` (`TOPICS`) | Que `claims` es un tópico válido y que el cuerpo trae `application_id`, `user_id`, `topic` y `resource`. ML no firma. | Cargar la URL y mirar el primer evento. |
| Renovación del token | `auth.py` | Códigos de error `invalid_grant`, `invalid_token`, `unauthorized_client` para detectar revocación. | Forzar una revocación en una cuenta de prueba. |
| Rate limit | `ratelimit.py` | Bucket de 50 y 5/s: **suposición** (ML no publica el número). | Mirar si aparecen 429 y ajustar. |
| Paginación | `client.py` (`search_offset`, límites por página y tope) | Que `limit` 50 y `offset` funcionan en `/orders/search`; la doc consultada es contradictoria sobre máximos. | Importar 30 días y comparar el total con ML. |

## 2.D. Riesgos y cómo volver atrás

| Riesgo | Detalle | Qué hacer |
|---|---|---|
| **Refresh token de un solo uso** | Cada renovación devuelve uno nuevo y el anterior deja de servir. El sistema ya lo cuida con un lock sobre la fila de la credencial. | **No** usar la misma app y la misma cuenta desde dos entornos a la vez (por ejemplo la PC de Kei y producción): se pisarían las renovaciones. Un entorno por conexión. Qué pasa exacto al autorizar dos veces: **A VERIFICAR**. |
| **Token revocado o vencido** | Si la app pasa meses sin llamar (entre 4 y 6, **A VERIFICAR**) o el dueño revoca permisos, la renovación falla: el sistema se desconecta solo, emite una alerta y hay que repetir la autorización. | Repetir el paso de autorización con el dueño de la cuenta. |
| **Notificaciones antes de conectar** | Antes de conectar no hay credencial y `/hooks/mercadolibre/<token>/` responde 403; ML puede apagar el tópico si hay fallos o demoras de más de 500 ms. | Cargar la URL de notificaciones **después** de conectar. Si el tópico se apagó, volver a suscribirse en la app. |
| **Respuestas que se mandan de verdad** | Responder preguntas y mensajes escribe en la cuenta real y el comprador lo ve. | Durante la prueba, no responder a compradores reales. |
| **Salud de publicaciones desactualizada** | Si ML retiró `health` de `/items` y se usa `/performance`, la pantalla Salud puede quedar vacía o mostrar datos viejos. | Verificar con una publicación real. No tomar decisiones con esa pantalla hasta validarla. |
| **Stock y precio** | Bloqueado por dos llaves. Cuando se active: con stock multiorigen, `PUT /items` puede responder 200 sin cambiar nada. | Mantener `ALLOW_CHANNEL_WRITES=false`. No prender hasta definir M12 y verificar el modelo de stock de la cuenta. |
| **Aprobación rápida de un reclamo** | Hay plazos con avisos a 24 y 4 horas, pero los textos son suposiciones. | Durante la prueba, mirar reclamos también en ML. |
| **Cuenta equivocada** | Alerta si se reconecta con otro vendedor; no bloquea. | Reconectar con la cuenta correcta. |

**Cómo desconectar:**
1. Desde Mercado Libre: revocar la autorización de la app en la cuenta del vendedor (la ruta exacta en el sitio de ML: **A VERIFICAR**). Cuando la renovación falle, el sistema se desconecta solo con una alerta.
2. Desde el sistema: igual que en Tiendanube, **no hay botón de Desconectar**; se borra la credencial desde el admin de soporte (`/soporte/`). Lo importado se conserva.
3. Quitar la URL de notificaciones de la app de ML para que deje de mandar avisos a un servidor apagado.

---

# 3. Resumen de qué falta para dejar las dos integraciones listas

| # | Qué falta | Quién | Plataforma |
|---|---|---|---|
| 1 | Servidor con HTTPS, dominio, correo y Sentry (DDEV-3, 7, 8). Hoy el sistema solo corre en la PC de Kei. | Kei y Deutsch | Ambas |
| 2 | Crear la app en Partners con los scopes y la URL de redirección de arriba (DDEV-10 a 13). | Kei, con cuenta de socio | Tiendanube |
| 3 | Crear la app en el portal de desarrolladores de ML, elegir permisos funcionales y cargar la URI de redirect (DDEV-15 a 22). | Kei | Mercado Libre |
| 4 | Autorización por el dueño de cada cuenta. | Dueño de la cuenta | Ambas |
| 5 | Cargar variables de entorno en el servidor y reiniciar. | Kei | Ambas |
| 6 | Cargar `TN_USER_AGENT` con el formato `Sistema Deutsch (email)`. | Kei | Tiendanube |
| 7 | Registrar los 3 webhooks de privacidad en Partners. | Kei | Tiendanube |
| 8 | Validar contra la cuenta real todo lo listado en 1.C y 2.C (DDEV-36 a 39, 41; spike DDEV-14 de Envío Nube). | Kei con Deutsch | Ambas |
| 9 | Verificar `/performance` y el campo `health`, y el endpoint de `billing_info`. | Kei | Mercado Libre |
| 10 | Redefinir el spike DDEV-23: era "convivencia con Contabilium" y Contabilium se descartó. | Kei | Mercado Libre |
| 11 | Para M12: leer ubicaciones, pedir `write_products` y volver a autorizar la app, y preparar lotes de 50 variantes. | Kei | Tiendanube |
| 12 | Decidir si hace falta un botón de **Desconectar** en la pantalla de integraciones (hoy solo hay admin de soporte). | Decisión de Deutsch y Kei | Ambas |

# 4. Lista de "A VERIFICAR" de este documento

1. Dominio definitivo del panel (`panel.deutsch.com.ar` o `mayoristas.deutsch.com.ar`).
2. Si Partners acepta `http://localhost` como URL de redirección y si ML la acepta como redirect URI.
3. Nombres exactos de los scopes en el portal de Partners y revisión de Tiendanube para una app de una sola tienda.
4. Cantidad de ubicaciones de la tienda de Deutsch (para publicar stock).
5. Si Tiendanube acepta todavía `Authentication: bearer` y si rechaza un `User-Agent` sin contacto.
6. Formato de la firma HMAC de los webhooks de Tiendanube (hex o base64).
7. Si el admin de Tiendanube permite ver y borrar los webhooks registrados por la app.
8. Nombres exactos de los permisos funcionales de ML y cuáles hacen falta.
9. Si ML permite pedir solo lectura primero y después ampliar sin crear otra app.
10. Si existe el tópico `claims` de notificaciones de ML y la política de reintentos.
11. Qué pasa en ML al autorizar dos veces la misma app y cuenta (invalidación del refresh token).
12. Vigencia del refresh token de ML (4 o 6 meses de inactividad).
13. Si hace falta una app de Mercado Pago aparte (separación del 30/08/2026).
14. Campo `health` de `/items` y ruta de `/performance`.
15. Endpoint vigente de `billing_info`.
16. Estructura real de errores de mensajería, motivos de reclamo y estados de devolución (hoy suposiciones en `labels.py`).
17. Datos reales de Flex (SLA, subestados) y de costos de envío.
18. Si la cuenta de ML usa stock multiorigen y User Products.
19. Ruta en el sitio de ML para revocar la autorización de la app.
20. Si hay plan de Tiendanube suficiente para la Labels API y qué hace exactamente Envío Nube (spike DDEV-14).
