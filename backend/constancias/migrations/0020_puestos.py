"""Puestos de la Facultad (quién firma), editables por el administrador.

Antes el Director salía de la configuración y cada tipo guardaba cargo y nombre
escritos a mano. Ahora hay un catálogo y cada tipo elige un puesto de él. Los campos
viejos se quitan en la migración siguiente (Postgres no deja cambiar la tabla en la
misma transacción en que se escribieron las llaves).
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

OTROS = ("Secretario Académico", "Secretario Administrativo", "Control Escolar")


def sembrar(apps, schema_editor):
    """Crea los puestos de fábrica y enlaza a cada tipo con quien ya firmaba."""
    Puesto = apps.get_model("constancias", "Puesto")
    TipoDocumento = apps.get_model("constancias", "TipoDocumento")
    Puesto.objects.create(
        cargo=settings.FIRMANTE_CARGO,
        nombre=settings.FIRMANTE_NOMBRE,
        es_director=True,
    )
    for puesto in OTROS:
        Puesto.objects.create(
            cargo=f"{puesto} de la {settings.DEPENDENCIA}, {settings.UNIDAD}"
        )
    for tipo in TipoDocumento.objects.exclude(firmante_cargo="").order_by("numero"):
        firma = {"cargo": tipo.firmante_cargo, "nombre": tipo.firmante_nombre}
        puesto = Puesto.objects.filter(**firma).first()
        if puesto is None:
            # Un puesto de fábrica aún sin nombre ni documentos se completa.
            puesto = Puesto.objects.filter(
                cargo=firma["cargo"], nombre="", es_director=False, tipos=None
            ).first() or Puesto(cargo=firma["cargo"])
            puesto.nombre = firma["nombre"]
            puesto.save()
        tipo.puesto_firmante = puesto
        tipo.save(update_fields=["puesto_firmante"])


def devolver(apps, schema_editor):
    """Reversa: cada tipo vuelve a guardar el cargo y el nombre."""
    TipoDocumento = apps.get_model("constancias", "TipoDocumento")
    for tipo in TipoDocumento.objects.exclude(puesto_firmante=None):
        tipo.firmante_cargo = tipo.puesto_firmante.cargo
        tipo.firmante_nombre = tipo.puesto_firmante.nombre
        tipo.save(update_fields=["firmante_cargo", "firmante_nombre"])


class Migration(migrations.Migration):
    dependencies = [
        ("constancias", "0019_periodos_vacacionales"),
    ]

    operations = [
        migrations.CreateModel(
            name="Puesto",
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
                ("cargo", models.CharField(max_length=200, verbose_name="puesto")),
                ("nombre", models.CharField(blank=True, max_length=120)),
                ("es_director", models.BooleanField(default=False, editable=False)),
            ],
            options={
                "verbose_name": "puesto y firmante",
                "verbose_name_plural": "puestos y firmantes",
                "ordering": ["id"],
            },
        ),
        migrations.AddField(
            model_name="tipodocumento",
            name="puesto_firmante",
            field=models.ForeignKey(
                blank=True,
                help_text="Vacío = firma el Director de la Facultad.",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="tipos",
                to="constancias.puesto",
                verbose_name="quién firma",
            ),
        ),
        migrations.RunPython(sembrar, devolver),
    ]
