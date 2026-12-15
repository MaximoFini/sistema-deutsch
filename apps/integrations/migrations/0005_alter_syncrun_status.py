from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("integrations", "0004_inboundevent_updated_at"),
    ]

    operations = [
        migrations.AlterField(
            model_name="syncrun",
            name="status",
            field=models.CharField(
                choices=[("running", "En curso"), ("ok", "OK"), ("partial", "OK con errores"), ("error", "Error")],
                default="running",
                max_length=10,
            ),
        ),
    ]
