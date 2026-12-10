from django.db import migrations

from apps.accounting import defaults


def seed(apps, schema_editor):
    Account = apps.get_model("accounting", "Account")
    AccountRole = apps.get_model("accounting", "AccountRole")
    PostingRule = apps.get_model("accounting", "PostingRule")
    CostCenter = apps.get_model("accounting", "CostCenter")
    ChannelCostCenter = apps.get_model("accounting", "ChannelCostCenter")
    AlertType = apps.get_model("alerts", "AlertType")
    Group = apps.get_model("auth", "Group")

    by_code = {}
    for code, name in defaults.PLAN:
        parent = by_code.get(code.rsplit(".", 1)[0]) if "." in code else None
        by_code[code], _ = Account.objects.get_or_create(
            code=code,
            defaults={"name": name, "parent": parent, "allows_manual": code not in defaults.AUTOMATIC_ONLY},
        )
    for role, (code, label) in defaults.ROLES.items():
        AccountRole.objects.get_or_create(role=role, defaults={"label": label, "account": by_code.get(code)})
    for event_type, (label, lines) in defaults.RULES.items():
        PostingRule.objects.get_or_create(event_type=event_type, defaults={"label": label, "lines": lines})
    centers = {}
    for order, name in enumerate(defaults.COST_CENTERS):
        centers[name], _ = CostCenter.objects.get_or_create(name=name, parent=None, defaults={"order": order})
        CostCenter.objects.get_or_create(name=name, parent=centers[name], defaults={"order": 0})
    for channel, name in defaults.CHANNEL_COST_CENTERS.items():
        ChannelCostCenter.objects.get_or_create(channel_code=channel, defaults={"cost_center": centers[name]})
    alert_type, created = AlertType.objects.get_or_create(
        code="accounting.entry_pending",
        defaults={
            "name": "Un asiento contable quedó pendiente",
            "severity": "warning",
            "owner": "Administrador",
            "expected_action": "Configurar la cuenta que falta y reprocesar en Contabilidad › Pendientes.",
            "send_email": False,
        },
    )
    if created:
        alert_type.roles.set([Group.objects.get_or_create(name="Administrador")[0]])


class Migration(migrations.Migration):
    dependencies = [
        ("accounting", "0001_initial"),
        ("alerts", "0011_clasificar_avisos"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
