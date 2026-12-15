from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.labeling import pdf
from apps.labeling.models import LabelSize, VariantCode


class Command(BaseCommand):
    help = "Hoja de prueba para la impresora: una etiqueta con variante, una sin variantes y una con nombre largo."

    def add_arguments(self, parser):
        parser.add_argument("--salida", default="etiquetas_prueba.pdf")
        parser.add_argument(
            "--tamano", type=int, default=0, help="id del tamaño (por defecto, el predeterminado)"
        )
        parser.add_argument("--codigos", default="", help="códigos extra separados por coma")

    def handle(self, *args, **options):
        size = LabelSize.objects.filter(pk=options["tamano"]).first() if options["tamano"] else None
        size = size or LabelSize.objects.filter(is_default=True).first()
        rows = list(VariantCode.objects.filter(variant__is_active=True).select_related("variant__product"))
        if not rows:
            raise CommandError("No hay códigos: corré primero `generar_codigos`.")
        with_attrs = next((r for r in rows if r.variant.attributes), rows[0])
        without = next((r for r in rows if not r.variant.attributes), rows[0])
        longest = max(rows, key=lambda r: len(r.variant.product.name))
        extra = [c.strip().upper() for c in options["codigos"].split(",") if c.strip()]
        extra_rows = [r for r in rows if r.code in extra]
        picked = list({r.pk: r for r in (with_attrs, without, longest, *extra_rows)}.values())
        Path(options["salida"]).write_bytes(pdf.build_labels_pdf(picked, size))
        self.stdout.write(f"{len(picked)} etiquetas de prueba en {options['salida']} ({size.name}).")
