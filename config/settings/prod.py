from .base import *  # noqa: F403
from .base import env

DEBUG = False
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    "private": {  # comprobantes de la tienda mayorista: fuera de MEDIA_ROOT, sin URL pública
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": PRIVATE_MEDIA_ROOT, "base_url": None},  # noqa: F405
    },
}

# HSTS solo para el subdominio del panel: no se fuerza a todo deutsch.com.ar (la tienda TN y otros
# servicios del dominio no los controlamos), por eso no hay includeSubDomains ni preload.
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

# El healthcheck del contenedor entra por http://localhost sin pasar por Caddy: sin esta excepción
# SECURE_SSL_REDIRECT lo redirige a https y el contenedor figura como caído. (Además el compose manda
# X-Forwarded-Proto: https.)
SECURE_REDIRECT_EXEMPT = [r"^health/$"]

# IP real del cliente detrás de Caddy. Caddy agrega la IP que ve al final de X-Forwarded-For, así que con
# UN proxy propio delante la última entrada es la confiable (las anteriores las puede escribir el cliente).
# Sin esto, REMOTE_ADDR es siempre la del proxy: todos los clientes comparten el mismo contador de
# intentos de django-axes y de los topes de registro/recuperación (uno bloquea a todos), o, si se
# confiara a ciegas en el header, cualquiera podría esquivar los bloqueos cambiando X-Forwarded-For.
# Si se agrega otro proxy (por ejemplo Cloudflare), subir TRUSTED_PROXY_COUNT y AXES_IPWARE_PROXY_COUNT.
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT", default=1)
AXES_IPWARE_PROXY_COUNT = env.int("AXES_IPWARE_PROXY_COUNT", default=1)
AXES_IPWARE_META_PRECEDENCE_ORDER = tuple(
    env.list("AXES_IPWARE_META_PRECEDENCE_ORDER", default=["HTTP_X_FORWARDED_FOR", "REMOTE_ADDR"])
)

# Content-Security-Policy: Django 5.2 no la trae; se manda en modo solo-reporte desde el Caddyfile
# (deploy/Caddyfile), así no rompe nada mientras se afina. Ver ahí la política y por qué usa 'unsafe-inline'.
