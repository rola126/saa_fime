from django.db import migrations, models

import constancias.models


def dar_codigo(apps, schema_editor):
    """Las fichas que ya existían reciben cada una el suyo."""
    for ficha in apps.get_model("pagos", "Ficha").objects.all():
        ficha.codigo = constancias.models.nuevo_codigo()
        ficha.save(update_fields=["codigo"])


class Migration(migrations.Migration):
    dependencies = [("pagos", "0003_foto_del_ticket")]

    operations = [
        migrations.AddField(
            model_name="ficha",
            name="folio_ticket",
            field=models.CharField(blank=True, default="", max_length=40),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="ficha",
            name="codigo",
            field=models.CharField(editable=False, max_length=12, null=True),
        ),
        migrations.RunPython(dar_codigo, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="ficha",
            name="codigo",
            field=models.CharField(
                default=constancias.models.nuevo_codigo,
                editable=False,
                max_length=12,
                unique=True,
            ),
        ),
    ]
