"""Varias cosas en una ficha, a quién se le cobra cada una y quién pagó."""

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models

import pagos.models

TIPOS = [("alumno", "Alumno"), ("exalumno", "Exalumno"), ("externo", "Externo")]


def lo_ya_hecho(apps, schema_editor):
    """Cada ficha pasa con lo que cobraba y con quién la paga."""
    ficha = apps.get_model("pagos", "Ficha")
    renglon = apps.get_model("pagos", "Renglon")
    renglon.objects.bulk_create(
        renglon(ficha=f, concepto_id=f.concepto_id, cantidad=1, precio=f.monto)
        for f in ficha.objects.order_by("pk")
    )
    ficha.objects.exclude(tercero=None).update(tipo="externo")


class Migration(migrations.Migration):
    dependencies = [("pagos", "0010_terceros")]

    operations = [
        migrations.AddField(
            model_name="concepto",
            name="para",
            field=models.JSONField(default=pagos.models.solo_alumnos),
        ),
        migrations.AddField(
            model_name="ficha",
            name="tipo",
            field=models.CharField(choices=TIPOS, default="alumno", max_length=8),
            preserve_default=False,
        ),
        migrations.CreateModel(
            name="Renglon",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "cantidad",
                    models.PositiveSmallIntegerField(
                        validators=[django.core.validators.MinValueValidator(1)]
                    ),
                ),
                ("precio", models.DecimalField(decimal_places=2, max_digits=8)),
                (
                    "concepto",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to="pagos.concepto",
                    ),
                ),
                (
                    "ficha",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="renglones",
                        to="pagos.ficha",
                    ),
                ),
            ],
            options={"ordering": ["id"]},
        ),
        migrations.RunPython(lo_ya_hecho, migrations.RunPython.noop),
        # Postgres no cambia una tabla con llaves recién escritas y sin revisar.
        migrations.RunSQL("SET CONSTRAINTS ALL IMMEDIATE", migrations.RunSQL.noop),
        migrations.RemoveField(model_name="ficha", name="concepto"),
    ]
