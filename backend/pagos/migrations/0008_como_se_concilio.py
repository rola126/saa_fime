import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import F


def marcar_conciliados(apps, schema_editor):
    """Lo que ya comprobaba un pago ya estaba conciliado."""
    depositos = apps.get_model("pagos", "Deposito").objects
    depositos.exclude(pago=None).update(conciliado=F("subido"))


class Migration(migrations.Migration):

    dependencies = [
        ("pagos", "0007_deposito_del_banco"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterModelOptions(
            "deposito", {"ordering": ["-fecha", "-monto", "pk"]}
        ),
        migrations.AddField(
            "deposito", "concepto", models.CharField(blank=True, max_length=200)
        ),
        migrations.AddField("deposito", "conciliado", models.DateTimeField(null=True)),
        migrations.AddField(
            "deposito",
            "conciliado_por",
            models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RunPython(marcar_conciliados, migrations.RunPython.noop),
    ]
