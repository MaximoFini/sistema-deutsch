from django.db import migrations


def crear_rubros(apps, schema_editor):
    """Cada categoría de texto que ya tienen los productos pasa a ser un rubro del catálogo controlado."""
    Product = apps.get_model("catalog", "Product")
    Rubro = apps.get_model("catalog", "Rubro")
    for name in (
        Product.objects.exclude(category="").order_by().values_list("category", flat=True).distinct()
    ):
        rubro, _ = Rubro.objects.get_or_create(parent=None, name=name.strip()[:100])
        Product.objects.filter(category=name, rubro__isnull=True).update(rubro=rubro)


class Migration(migrations.Migration):
    dependencies = [("catalog", "0006_product_kind_rubro_product_rubro_and_more")]
    operations = [migrations.RunPython(crear_rubros, migrations.RunPython.noop)]
