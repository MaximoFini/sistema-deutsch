# Sistema Deutsch

Centro de pedidos y capa operativa de Deutsch sobre Contabilium (fase 1), diseñado como núcleo de un ERP que más adelante reemplaza a Contabilium.

- Tickets y PRD: Plane, proyecto **Desarrollo Deutsch** (DDEV).
- Decisiones técnicas: [`docs/adr/0001-arquitectura-base.md`](docs/adr/0001-arquitectura-base.md).
- Specs (Spec-Driven Development): `specs/<feature>/` con `requirements.md`, `design.md` y `tasks.md`.
- Reemplazo de Contabilium (módulo M11): [`specs/reemplazo-contabilium/`](specs/reemplazo-contabilium/requirements.md), [`docs/contabilium/`](docs/contabilium/README.md) (relevamiento y plan de 17 tickets) y [ADR 0002](docs/adr/0002-reemplazo-de-contabilium.md).
- Modelo de datos: [`docs/erd.md`](docs/erd.md). Guías de uso y estilo: `docs/ux/`. Runbooks: `docs/runbooks/`.

## Regla de oro

Hoy Contabilium es dueño de stock, precios, clientes (datos fiscales) y facturación; la fuente de cada dato está en `core.DataSource` y los módulos nuevos no escriben lo que no es del sistema. El sistema **no escribe stock ni precio** en Mercado Libre ni Tiendanube: hay un interruptor por canal, apagado, que además exige `ALLOW_CHANNEL_WRITES=true` en el servidor. Eso cambia recién con RC-14, que no se ejecuta sin el OK explícito del dueño del negocio.

## Levantar el proyecto en local (Windows, sin Docker)

Requisitos: [uv](https://docs.astral.sh/uv/) y PostgreSQL 17 instalados.

1. Dependencias (instala Python 3.12 si hace falta):
   ```bash
   uv sync
   ```
2. Base de datos: el proyecto usa **su propio Postgres** en el puerto 5433, con los datos en `local/pgdata` (no toca otro Postgres que tengas instalado). La primera vez:
   ```bash
   # elegí una contraseña y ponela también en DATABASE_URL de .env (copiado de .env.example, puerto 5433)
   "C:/Program Files/PostgreSQL/17/bin/initdb.exe" -D local/pgdata -U deutsch -W --auth=scram-sha-256 -E UTF8 --locale=C
   ```
   Cada vez que prendas la PC (arranca el servidor de base):
   ```bash
   "C:/Program Files/PostgreSQL/17/bin/pg_ctl.exe" -D local/pgdata -o "-p 5433" -l local/postgres.log start
   ```
   Y una sola vez, crear la base: `createdb -h localhost -p 5433 -U deutsch deutsch_dev`
3. Migraciones y superusuario de soporte:
   ```bash
   uv run python manage.py migrate
   uv run python manage.py createsuperuser
   ```
4. CSS (descarga el binario de Tailwind la primera vez) y servidor:
   ```bash
   uv run python manage.py tailwind build
   uv run python manage.py runserver
   ```
5. Worker de tareas (otra terminal): procesa eventos de canales, emails y tareas periódicas.
   ```bash
   uv run python manage.py procrastinate worker
   ```

Variables que conviene conocer (ver `.env.example`): `ALLOW_CHANNEL_WRITES` (regla de oro), `ACCOUNTING_ENABLED` (enciende el motor contable) y `ARCA_PADRON_BACKEND` (consulta de padrón, cuando haya certificado de ARCA).

Panel: http://localhost:8000 · soporte técnico (Django admin, solo superusuarios): http://localhost:8000/soporte/

## Tests y calidad

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Los tests usan la base de `.env` y crean una base temporal `test_<nombre>` (el usuario necesita permiso `CREATEDB`).

## Estructura

```
config/          settings (base, local, test, prod), urls
apps/core        modelos base, fuente de verdad, logs sin secretos, health
apps/accounts    usuarios, roles, permisos sumados/quitados, login
apps/audit       auditoría inmutable
apps/alerts      alertas en panel y por email
apps/catalog     productos, variantes, rubros, publicaciones y vínculos con los canales
apps/inventory   depósitos, stock, movimientos, ajustes y transferencias
apps/pricing     listas de precio con vigencia, costos, rentabilidad y aumentos masivos
apps/customers   clientes: ficha comercial y fiscal, consulta de padrón
apps/sales       documentos de venta genéricos, pagos, envíos, devoluciones, pedidos manuales
apps/fulfillment preparación, tandas de picking y despacho
apps/conversations preguntas, mensajes y reclamos de Mercado Libre
apps/wholesale   tienda mayorista: cuentas, carrito, pedidos, faltantes
apps/accounting  contabilidad: plan de cuentas, motor de asientos, centros de costo (apagada por defecto)
apps/reports     reportes con exportación a Excel
apps/integrations framework de canales: webhooks, cola, reintentos, credenciales, interruptores
deploy/          Docker, compose, Caddy, backups (despliegue diferido)
```

## Despliegue

Diferido hasta tener servidor (Hetzner, ver ADR). Todo lo necesario está en `deploy/` y `.github/workflows/`; ver [`deploy/README.md`](deploy/README.md).
