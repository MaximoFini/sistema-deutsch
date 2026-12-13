from django.db import migrations

SYSTEM = [
    ("payment", "Cobro de pedido"),
    ("transfer", "Transferencia entre cuentas"),
    ("reversal", "Reversión"),
]
USER = [
    "Comisiones bancarias",
    "Impuesto a los débitos y créditos",
    "Retenciones sufridas",
    "Gastos varios",
    "Ingresos varios",
]


def seed(apps, schema_editor):
    Concept = apps.get_model("treasury", "Concept")
    AlertType = apps.get_model("alerts", "AlertType")
    Group = apps.get_model("auth", "Group")
    for code, name in SYSTEM:
        Concept.objects.get_or_create(code=code, defaults={"name": name})
    for name in USER:
        Concept.objects.get_or_create(name=name)
    alert_type, created = AlertType.objects.get_or_create(
        code="treasury.collection_failed",
        defaults={
            "name": "Un cobro no se pudo registrar en tesorería",
            "severity": "warning",
            "owner": "Administrador",
            "expected_action": "Revisar la cuenta del medio de cobro en Tesorería › Medios de cobro y cargar el ingreso a mano.",
            "send_email": False,
        },
    )
    if created:
        alert_type.roles.set([Group.objects.get_or_create(name="Administrador")[0]])


class Migration(migrations.Migration):
    dependencies = [
        ("treasury", "0001_tesoreria_inicial"),
        ("alerts", "0011_clasificar_avisos"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
