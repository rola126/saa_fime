"""Validación digital: código de verificación y PDF guardado; se retira el sello."""

import secrets

import django.db.models.deletion
from django.db import migrations, models

ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def asignar_codigos(apps, schema_editor):
    """Da un código de verificación a cada documento que ya existía."""
    Documento = apps.get_model("constancias", "Documento")
    usados = set()
    for pk in Documento.objects.values_list("pk", flat=True):
        while True:
            codigo = "".join(secrets.choice(ALFABETO) for _ in range(12))
            if codigo not in usados:
                break
        usados.add(codigo)
        Documento.objects.filter(pk=pk).update(codigo=codigo)


class Migration(migrations.Migration):
    dependencies = [
        ("constancias", "0005_destinatario_opcional_en_estudios"),
    ]

    operations = [
        migrations.AddField(
            model_name="documento",
            name="codigo",
            field=models.CharField(
                editable=False, max_length=12, null=True, unique=True
            ),
        ),
        migrations.AddField(
            model_name="documento",
            name="huella_pdf",
            field=models.CharField(
                blank=True, db_index=True, editable=False, max_length=64
            ),
        ),
        migrations.RunPython(asignar_codigos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="documento",
            name="codigo",
            field=models.CharField(editable=False, max_length=12, unique=True),
        ),
        migrations.RemoveField(model_name="documento", name="sello"),
        migrations.CreateModel(
            name="ArchivoPdf",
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
                ("contenido", models.BinaryField(editable=False)),
                (
                    "documento",
                    models.OneToOneField(
                        editable=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="archivo",
                        to="constancias.documento",
                    ),
                ),
            ],
        ),
    ]
