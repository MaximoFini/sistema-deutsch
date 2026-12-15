from django.core.management.base import BaseCommand

from apps.labeling import codes


class Command(BaseCommand):
    help = "Asigna un código de etiqueta a toda variante activa que no lo tenga (idempotente)."

    def handle(self, *args, **options):
        created, had = codes.assign_missing()
        self.stdout.write(f"{created} códigos generados, {had} ya existían.")
