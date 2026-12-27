"""Las optativas, y las materias que lleva cada grupo aunque nadie las dé todavía."""

import django.db.models.deletion
from django.db import migrations, models


def llenar(apps, _):
    """Los grupos ya abiertos se quedan con las materias que hoy muestran."""
    Clase = apps.get_model("horarios", "Clase")
    Materia = apps.get_model("horarios", "Materia")
    for grupo in apps.get_model("horarios", "Grupo").objects.all():
        for materia in Materia.objects.filter(
            plan=grupo.plan_id, semestre=grupo.semestre
        ):
            Clase.objects.get_or_create(grupo=grupo, materia=materia)


def vaciar(apps, _):
    """Antes, una materia sin docente no se guardaba."""
    apps.get_model("horarios", "Clase").objects.filter(docente=None).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("constancias", "0037_permisos_de_horarios"),
        ("horarios", "0001_inicial"),
    ]

    operations = [
        migrations.AddField(
            model_name="materia",
            name="optativa",
            field=models.BooleanField(default=False),
        ),
        migrations.AlterModelOptions(
            name="clase",
            options={
                "ordering": [
                    "materia__optativa",
                    "materia__semestre",
                    "materia__clave",
                ]
            },
        ),
        migrations.AlterField(
            model_name="clase",
            name="docente",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="clases",
                to="constancias.empleado",
            ),
        ),
        migrations.RunPython(llenar, vaciar),
    ]
