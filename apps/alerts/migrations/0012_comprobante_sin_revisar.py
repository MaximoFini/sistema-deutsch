from django.db import migrations


def seed(apps, schema_editor):
    AlertType = apps.get_model("alerts", "AlertType")
    Group = apps.get_model("auth", "Group")
    alert_type, created = AlertType.objects.get_or_create(
        code="wholesale.receipt_unreviewed",
        defaults={
            "name": "Comprobante mayorista sin revisar",
            "severity": "warning",
            "owner": "Administrador",
            "expected_action": "Confirmar el pago o cancelar el pedido antes de que se cancele solo.",
            "send_email": True,
        },
    )
    if created or not alert_type.roles.exists():
        alert_type.roles.set([Group.objects.get_or_create(name="Administrador")[0]])


class Migration(migrations.Migration):
    dependencies = [("alerts", "0011_clasificar_avisos")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
