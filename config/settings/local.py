from .base import *  # noqa: F403

DEBUG = True

# Con DEBUG=True whitenoise sirve estáticos sin caché ni compresión: por un túnel (ngrok) cada pantalla
# bajaba de nuevo todo el CSS. Se comprimen las respuestas y se cachean los estáticos 10 minutos.
MIDDLEWARE.insert(1, "django.middleware.gzip.GZipMiddleware")  # noqa: F405
WHITENOISE_MAX_AGE = 600
