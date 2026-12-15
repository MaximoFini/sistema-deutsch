from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    name = "apps.integrations"
    verbose_name = "Integraciones"

    def ready(self):
        from . import (
            checks,  # noqa: F401  (registra los chequeos de `manage.py check`)
            registry,
        )

        registry.autodiscover()
