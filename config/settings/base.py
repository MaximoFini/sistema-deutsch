"""Settings base. Todo lo sensible o dependiente del entorno se lee de variables de entorno."""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "axes",
    "django_htmx",
    "django_tailwind_cli",
    "procrastinate.contrib.django",
    # Apps propias (orden = dependencias)
    "apps.core",
    "apps.accounts",
    "apps.audit",
    "apps.alerts",
    "apps.catalog",
    "apps.inventory",
    "apps.accounting",
    "apps.treasury",
    "apps.purchasing",
    "apps.pricing",
    "apps.customers",
    "apps.sales",
    "apps.fulfillment",
    "apps.labeling",
    "apps.integrations",
    "apps.conversations",
    "apps.wholesale",
    "apps.kei",
    "apps.reports",  # tiene que seguir siendo la última app propia (sincroniza los roles, ver accounts/roles.py)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "apps.core.middleware.StripNullBytesMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "axes.middleware.AxesMiddleware",
    "apps.wholesale.middleware.WholesaleHostMiddleware",
    "apps.core.usage.UsageMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.panel",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ATOMIC_REQUESTS"] = False
DATABASES["default"]["CONN_MAX_AGE"] = env.int("CONN_MAX_AGE", default=60)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "apps.accounts.backends.PanelBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:home"
LOGOUT_REDIRECT_URL = "accounts:login"
PASSWORD_RESET_TIMEOUT = 2 * 60 * 60  # 2 h

AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 0.5  # horas
AXES_LOCKOUT_PARAMETERS = ["username", "ip_address"]
AXES_USERNAME_FORM_FIELD = "username"
AXES_LOCKOUT_TEMPLATE = "accounts/lockout.html"  # mensaje en castellano (no el de django-axes)
# Mismo bloqueo para el panel y la tienda mayorista; cambia solo la pantalla (M8).
AXES_LOCKOUT_CALLABLE = "apps.wholesale.lockout.lockout_response"

LANGUAGE_CODE = "es-ar"
# Solo castellano argentino: un navegador en «es» o «es-ES» no cambia el formato de los números (1.234,56).
LANGUAGES = [("es-ar", "Español (Argentina)")]
TIME_ZONE = "America/Argentina/Buenos_Aires"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "media/"
MEDIA_ROOT = env.path("MEDIA_ROOT", default=BASE_DIR / "media")
# Archivos privados (comprobantes de pago de la tienda mayorista): fuera de MEDIA_ROOT y sin URL pública.
# Solo se sirven a través de una vista con permiso.
PRIVATE_MEDIA_ROOT = env.path("PRIVATE_MEDIA_ROOT", default=BASE_DIR / "private_media")

TAILWIND_CLI_SRC_CSS = "assets/css/source.css"
TAILWIND_CLI_DIST_CSS = "css/panel.css"

EMAIL_CONFIG = env.email_url("EMAIL_URL", default="consolemail://")
vars().update(EMAIL_CONFIG)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Sistema Deutsch <no-reply@deutsch.com.ar>")

FIELD_ENCRYPTION_KEYS = env.list("FIELD_ENCRYPTION_KEY")
ALLOW_CHANNEL_WRITES = env.bool("ALLOW_CHANNEL_WRITES", default=False)

# M10-01 (DDEV-68): registro de uso del panel sin datos personales. Se puede apagar sin romper nada.
USAGE_METRICS_ENABLED = env.bool("USAGE_METRICS_ENABLED", default=True)
USAGE_RETENTION_DAYS = env.int("USAGE_RETENTION_DAYS", default=180)

# ── Tiendanube (M1) ──
TN_APP_ID = env("TN_APP_ID", default="")
TN_CLIENT_SECRET = env("TN_CLIENT_SECRET", default="")
TN_USER_AGENT = env("TN_USER_AGENT", default="Sistema Deutsch")
TN_API_VERSION = env("TN_API_VERSION", default="2025-03")
TN_WEBHOOKS_BASE_URL = env("TN_WEBHOOKS_BASE_URL", default="")  # vacío en local: sin webhooks
TN_ORDERS_RECONCILE_MINUTES = env.int("TN_ORDERS_RECONCILE_MINUTES", default=5)
TN_INITIAL_ORDER_DAYS = env.int("TN_INITIAL_ORDER_DAYS", default=30)
# Canal que alimenta el stock del sistema hasta la integración directa con Contabilium (M8).
STOCK_FEED_CHANNEL = env("STOCK_FEED_CHANNEL", default="tiendanube")

# ── Mercado Libre (M2) ──
ML_APP_ID = env("ML_APP_ID", default="")
ML_CLIENT_SECRET = env("ML_CLIENT_SECRET", default="")
ML_REDIRECT_URI = env("ML_REDIRECT_URI", default="")
# Token secreto en la URL del webhook de Mercado Libre (/hooks/mercadolibre/<token>/). Vacío: se rechaza todo.
ML_WEBHOOK_TOKEN = env("ML_WEBHOOK_TOKEN", default="")
ML_SITE = env("ML_SITE", default="MLA")
ML_POLL_MINUTES = env.int("ML_POLL_MINUTES", default=5)
ML_LABEL_FORMAT = env("ML_LABEL_FORMAT", default="pdf")  # pdf | zpl2 (impresora a confirmar)
ML_INITIAL_ORDER_DAYS = env.int("ML_INITIAL_ORDER_DAYS", default=30)

# ── Catálogo maestro (M3) ──
CATALOG_SUSPICIOUS_PRICE_MIN = env.int("CATALOG_SUSPICIOUS_PRICE_MIN", default=1000)
CATALOG_PRICE_DIFF_PCT = env.int("CATALOG_PRICE_DIFF_PCT", default=30)
CONTABILIUM_WHOLESALE_INCLUDES_VAT = env.bool("CONTABILIUM_WHOLESALE_INCLUDES_VAT", default=False)
CONTABILIUM_MAX_FILE_MB = 5

# ── Centro de pedidos (M4) ──
ORDERS_FLEX_WARNING_MINUTES = env.int("ORDERS_FLEX_WARNING_MINUTES", default=120)
ORDERS_MANUAL_PENDING_HOURS = env.int("ORDERS_MANUAL_PENDING_HOURS", default=24)

# ── Operación de Mercado Libre (M6) ──
ML_QUESTION_WARNING_HOURS = env.int("ML_QUESTION_WARNING_HOURS", default=12)
# Solo se avisa por preguntas hechas en los últimos N días (las viejas importadas no generan avisos).
ML_QUESTION_ALERT_MAX_AGE_DAYS = env.int("ML_QUESTION_ALERT_MAX_AGE_DAYS", default=3)
ML_CLAIM_WARNING_HOURS = sorted(env.list("ML_CLAIM_WARNING_HOURS", cast=int, default=[24, 4]), reverse=True)
ML_HEALTH_MIN_SCORE = env.float("ML_HEALTH_MIN_SCORE", default=0.7)
# Enlaces a Mercado Libre ({id} = publicación, {order_id} = venta). Se confirman con la cuenta real.
ML_LISTING_EDIT_URL = env(
    "ML_LISTING_EDIT_URL", default="https://www.mercadolibre.com.ar/publicaciones/{id}/modificar"
)
ML_CLAIM_URL = env("ML_CLAIM_URL", default="https://www.mercadolibre.com.ar/ventas/{order_id}/detalle")
ML_SIZE_CHART_TTL_HOURS = env.int("ML_SIZE_CHART_TTL_HOURS", default=24)

# ── Preparación y despacho (M5) ──
# Remitente del rótulo de transporte 10×15. Si falta el nombre, el rótulo dice "Deutsch".
LABEL_CODE_PREFIX = env("LABEL_CODE_PREFIX", default="DEU-")  # prefijo del código de las etiquetas QR
SENDER_NAME = env("SENDER_NAME", default="")
SENDER_TAX_ID = env("SENDER_TAX_ID", default="")
SENDER_ADDRESS = env("SENDER_ADDRESS", default="")
SENDER_PHONE = env("SENDER_PHONE", default="")
# Enlace al pedido en el admin de Tiendanube; {id} = id del pedido en TN. Vacía: solo el texto.
TN_ADMIN_ORDER_URL = env("TN_ADMIN_ORDER_URL", default="")
FULFILLMENT_MAX_BATCH = env.int("FULFILLMENT_MAX_BATCH", default=60)

# ── Reportes (M7) ──
# Veces que una variante tiene que quedar en 0 en el período para figurar en "Se agotan seguido".
REPORTS_STOCKOUT_MIN_TIMES = env.int("REPORTS_STOCKOUT_MIN_TIMES", default=2)
# Ventas de ML por tanda al completar comisiones y costos de envío (la API se respeta con el límite de M0).
REPORTS_ML_FEES_BATCH = env.int("REPORTS_ML_FEES_BATCH", default=50)

# ── Tienda mayorista (M8) ──
# Ruta de la tienda en el servidor del panel. Con WHOLESALE_HOST (p. ej. mayoristas.deutsch.com.ar)
# ese dominio sirve la tienda en la raíz (etapa B), sin tocar código.
WHOLESALE_PATH = env("WHOLESALE_PATH", default="mayorista/")
WHOLESALE_HOST = env("WHOLESALE_HOST", default="")
# Dirección pública de la tienda para los enlaces de los emails (vacía: rutas relativas).
WHOLESALE_BASE_URL = env("WHOLESALE_BASE_URL", default="")
WHOLESALE_REGISTRATIONS_PER_IP_HOUR = env.int("WHOLESALE_REGISTRATIONS_PER_IP_HOUR", default=5)
# Los emails a clientes quedan en cola ("pendiente de envío") hasta que haya correo saliente real (DDEV-7).
STORE_EMAILS_ENABLED = env.bool(
    "STORE_EMAILS_ENABLED",
    default=EMAIL_CONFIG.get("EMAIL_BACKEND", "").endswith("smtp.EmailBackend"),
)
# M8a: un email que quedó más de estas horas en la cola no se manda ("Vencido, no enviado"); la aprobación
# y el rechazo del registro no vencen nunca.
STORE_EMAIL_MAX_AGE_HOURS = env.int("STORE_EMAIL_MAX_AGE_HOURS", default=72)
# M9-03 · invitaciones a los clientes mayoristas ya cargados. El envío está APAGADO hasta el día del
# lanzamiento: sin este interruptor no se genera ningún enlace ni se encola ningún email de invitación.
STORE_INVITATIONS_ENABLED = env.bool("STORE_INVITATIONS_ENABLED", default=False)
STORE_INVITATION_DAYS = env.int("STORE_INVITATION_DAYS", default=7)
# Límite de ritmo: invitaciones que se pueden encolar por hora (el resto queda «sin enviar» para la próxima).
STORE_INVITATIONS_PER_HOUR = env.int("STORE_INVITATIONS_PER_HOUR", default=200)
# Pedidos de «mandame otra invitación» desde el ingreso, por IP y por hora.
STORE_INVITATION_REQUESTS_PER_IP_HOUR = env.int("STORE_INVITATION_REQUESTS_PER_IP_HOUR", default=5)
# Ensayo (M9-R3.8): se registra qué se mandaría y no se encola ni se manda nada.
STORE_EMAIL_DRY_RUN = env.bool("STORE_EMAIL_DRY_RUN", default=False)

SENTRY_DSN = env("SENTRY_DSN", default="")
ENVIRONMENT_NAME = env("ENVIRONMENT_NAME", default="local")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"mask_secrets": {"()": "apps.core.logging.MaskSecretsFilter"}},
    "formatters": {"simple": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple", "filters": ["mask_secrets"]},
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "procrastinate": {"level": "WARNING"},
        "axes": {"level": "WARNING"},
    },
}

from apps.core.sentry import init as _init_sentry  # noqa: E402

_init_sentry(SENTRY_DSN, ENVIRONMENT_NAME)

# Contabilidad (RC-02): apagada hasta que el contador valide el plan de cuentas y las reglas.
# Apagada, `apps.accounting.services.post_event` no escribe nada y no falla.
ACCOUNTING_ENABLED = env.bool("ACCOUNTING_ENABLED", default=False)
# Padrón de ARCA (RC-03): ruta de una función `(cuit) -> dict | None`. Vacío = la consulta no está disponible
# (hace falta el certificado de ARCA, RC-05).
ARCA_PADRON_BACKEND = env.str("ARCA_PADRON_BACKEND", default="")
