"""Formato de la hoja por tipo de documento (oficial o sencillo)."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("constancias", "0010_foto_del_documento"),
    ]

    operations = [
        migrations.AddField(
            model_name="tipodocumento",
            name="formato",
            field=models.CharField(
                choices=[
                    ("oficial", "Oficial: texto formal, ATENTAMENTE y firmante"),
                    ("sencillo", "Sencillo: para enviar por correo, sin firmante"),
                ],
                default="oficial",
                help_text="Cómo se ve la hoja. Los documentos ya emitidos no cambian.",
                max_length=10,
            ),
        ),
    ]
