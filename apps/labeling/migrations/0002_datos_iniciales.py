from django.db import migrations

BAG = "Bolsa, esquina inferior derecha"
SIDE = "Sobre el producto, cara lateral"
RULES = {
    "Gorras": "Bolsa, cara trasera",
    "Trajes de baño": BAG,
    "Mallas de competición": BAG,
    "Indumentaria": BAG,
    "Antiparras": "Dorso de la caja",
    "Accesorios": SIDE,
    "Técnica y entrenamiento": SIDE,
    "Equipamiento de pileta": SIDE,
    "Fitness": SIDE,
    "Bolsos": "Etiqueta interior, costado",
    "Merchandising": "Etiqueta interior, costado",
}


def seed(apps, schema_editor):
    Size = apps.get_model("labeling", "LabelSize")
    Rule = apps.get_model("labeling", "PlacementRule")
    if not Size.objects.exists():
        Size.objects.create(name="60 x 40 mm", width_mm=60, height_mm=40, is_default=True)
    for category, text in RULES.items():
        Rule.objects.get_or_create(category=category, defaults={"text": text})


class Migration(migrations.Migration):
    dependencies = [("labeling", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
