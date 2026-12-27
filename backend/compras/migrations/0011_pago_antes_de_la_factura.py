import django.db.models.deletion
from django.db import migrations, models


def su_orden(apps, schema_editor):
    """La de su factura: hasta ahora todos los pagos tenían una."""
    factura = apps.get_model("compras", "Factura").objects.filter(
        pk=models.OuterRef("factura")
    )
    apps.get_model("compras", "Egreso").objects.update(
        orden=models.Subquery(factura.values("orden")[:1])
    )


class Migration(migrations.Migration):

    dependencies = [
        ("compras", "0010_comprobante_de_vigencia"),
    ]

    operations = [
        migrations.AddField(
            model_name="egreso",
            name="orden",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="pagos",
                to="compras.orden",
            ),
        ),
        migrations.RunPython(su_orden, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="egreso",
            name="orden",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="pagos",
                to="compras.orden",
            ),
        ),
        migrations.AlterField(
            model_name="egreso",
            name="factura",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="pagos",
                to="compras.factura",
            ),
        ),
    ]
