from django.db import migrations, models


class Migration(migrations.Migration):
    """M10-09 (DDEV-82): nivel con nombre propio, dueño y acción esperada por tipo de aviso, y registro de acción."""

    dependencies = [("alerts", "0009_m8a_manual_pending_name")]

    operations = [
        migrations.AlterField(
            model_name="alerttype",
            name="severity",
            field=models.CharField(
                choices=[("info", "Informativo"), ("warning", "Atención"), ("critical", "Crítico")],
                default="warning",
                max_length=10,
                verbose_name="nivel",
            ),
        ),
        migrations.AddField(
            model_name="alerttype",
            name="owner",
            field=models.CharField(
                blank=True, help_text="Quién se hace cargo.", max_length=60, verbose_name="dueño"
            ),
        ),
        migrations.AddField(
            model_name="alerttype",
            name="expected_action",
            field=models.CharField(
                blank=True,
                help_text="Qué tiene que hacer quien lo recibe.",
                max_length=200,
                verbose_name="acción esperada",
            ),
        ),
        migrations.AddField(
            model_name="alertreceipt",
            name="acted_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="se actuó"),
        ),
    ]
