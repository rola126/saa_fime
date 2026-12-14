"""Número de tipo de documento (01, 02…), para identificar el tipo de un vistazo."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import migrations, models

# Los dos tipos iniciales conservan su número aunque se hayan creado en otro orden.
FIJOS = {"Constancia de Estudios": 1, "Constancia de Terminación de Estudios": 2}


def asignar_numeros(apps, schema_editor):
    """Numera los tipos que ya existen: los iniciales primero y luego por antigüedad."""
    Tipo = apps.get_model("constancias", "TipoDocumento")
    tipos = list(Tipo.objects.order_by("id"))
    usados = {FIJOS[t.nombre] for t in tipos if t.nombre in FIJOS}
    libres = (n for n in range(1, 100) if n not in usados)
    for tipo in tipos:
        tipo.numero = FIJOS.get(tipo.nombre) or next(libres)
        tipo.save(update_fields=["numero"])


class Migration(migrations.Migration):
    dependencies = [("constancias", "0007_mes_y_anio_y_mecatronica")]

    operations = [
        migrations.AddField(
            model_name="tipodocumento",
            name="numero",
            field=models.PositiveSmallIntegerField(null=True, unique=True),
        ),
        migrations.RunPython(asignar_numeros, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="tipodocumento",
            name="numero",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text=(
                    "Número que identifica este tipo de documento (01, 02…). Se asigna "
                    "solo (déjalo en blanco); no se puede cambiar si ya hay documentos "
                    "de este tipo."
                ),
                unique=True,
                validators=[MinValueValidator(1), MaxValueValidator(99)],
                verbose_name="número de tipo",
            ),
        ),
        migrations.AlterModelOptions(
            name="tipodocumento",
            options={
                "ordering": ["numero"],
                "verbose_name": "tipo de documento",
                "verbose_name_plural": "tipos de documento",
            },
        ),
    ]
