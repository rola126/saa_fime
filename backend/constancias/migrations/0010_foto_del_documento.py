"""Fotografía del documento: columna de huella y tabla de la imagen."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("constancias", "0009_promedio_de_estudios"),
    ]

    operations = [
        migrations.AddField(
            model_name="documento",
            name="huella_foto",
            field=models.CharField(blank=True, editable=False, max_length=64),
        ),
        migrations.CreateModel(
            name="FotoDocumento",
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
                ("imagen", models.BinaryField()),
                (
                    "documento",
                    models.OneToOneField(
                        editable=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="foto",
                        to="constancias.documento",
                    ),
                ),
            ],
        ),
    ]
