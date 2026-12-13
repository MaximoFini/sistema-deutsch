"""Texto propuesto del email del presupuesto (RC-04). Deutsch lo revisa y lo edita desde el panel."""

from django.db import migrations

CODE = "quote_sent"
NAME = "Presupuesto enviado"
SUBJECT = "Presupuesto {presupuesto} de Deutsch"
BODY = (
    "Hola, {cliente}:\n\n"
    "Te mandamos adjunto el presupuesto {presupuesto} por {total}. Es válido hasta el {vence}.\n\n"
    "Si querés confirmarlo o cambiar algo, respondé este email."
)


def seed(apps, schema_editor):
    EmailTemplate = apps.get_model("wholesale", "EmailTemplate")
    EmailTemplate.objects.get_or_create(code=CODE, defaults={"name": NAME, "subject": SUBJECT, "body": BODY})


class Migration(migrations.Migration):
    dependencies = [("wholesale", "0008_rc04_presupuestos_remitos")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
