from django.db import migrations


def seed(apps, schema_editor):
    AlertType = apps.get_model("alerts", "AlertType")
    Group = apps.get_model("auth", "Group")
    alert_type, created = AlertType.objects.get_or_create(
        code="purchasing.void_with_sales",
        defaults={
            "name": "Compra anulada con ventas posteriores",
            "severity": "warning",
            "owner": "Administrador",
            "expected_action": "Revisar que el costo recalculado sea el esperado: lo ya vendido conserva el costo con el que salió.",
            "send_email": False,
        },
    )
    if created or not alert_type.roles.exists():
        alert_type.roles.set([Group.objects.get_or_create(name="Administrador")[0]])


class Migration(migrations.Migration):
    dependencies = [
        ("purchasing", "0001_initial"),
        ("alerts", "0011_clasificar_avisos"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
