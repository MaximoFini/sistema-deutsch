from django.apps import AppConfig


class LabelingConfig(AppConfig):
    name = "apps.labeling"
    verbose_name = "Etiquetas QR"

    def ready(self):
        from . import signals  # noqa: F401
