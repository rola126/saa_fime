"""Firmante propio por tipo de documento (p. ej. Control Escolar) y etiquetas del formato."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("constancias", "0011_formato_del_tipo"),
    ]

    operations = [
        migrations.AddField(
            model_name="tipodocumento",
            name="firmante_cargo",
            field=models.CharField(
                blank=True,
                help_text="Vacío = firma el Director de la Facultad (de la configuración). Si escribes un cargo, el documento lo imprime con el nombre de abajo.",
                max_length=200,
                verbose_name="cargo del firmante",
            ),
        ),
        migrations.AddField(
            model_name="tipodocumento",
            name="firmante_nombre",
            field=models.CharField(
                blank=True,
                help_text="Solo con un cargo propio. Si lo dejas vacío se imprime únicamente el cargo.",
                max_length=120,
                verbose_name="nombre del firmante",
            ),
        ),
        migrations.AlterField(
            model_name="tipodocumento",
            name="formato",
            field=models.CharField(
                choices=[
                    ("oficial", "Oficial: texto formal, con la validación al pie"),
                    (
                        "sencillo",
                        "Sencillo: texto corto y letra grande, con la validación debajo",
                    ),
                ],
                default="oficial",
                help_text="Cómo se ve la hoja. Los documentos ya emitidos no cambian.",
                max_length=10,
            ),
        ),
    ]
