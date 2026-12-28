"""Siembra las 4 series iniciales de oficios institucionales."""

from django.db import migrations

SERIES = (
    ("FIME/DIR", "Dirección", 1),
    ("FIME/SA", "Secretaría Académica", 2),
    ("FIME/SADM", "Secretaría Administrativa", 3),
    ("FIME/REC", "Correspondencia recibida", 4),
)


def sembrar(apps, schema_editor):
    """Crea las 4 series iniciales si no existen."""
    SerieOficio = apps.get_model("oficios", "SerieOficio")
    for prefijo, nombre, orden in SERIES:
        SerieOficio.objects.get_or_create(
            prefijo=prefijo,
            defaults={"nombre": nombre, "orden": orden, "activa": True},
        )


def revertir(apps, schema_editor):
    """Elimina solo las series semilla sin oficios asociados."""
    SerieOficio = apps.get_model("oficios", "SerieOficio")
    prefijos = [s[0] for s in SERIES]
    SerieOficio.objects.filter(prefijo__in=prefijos, oficios__isnull=True).delete()


class Migration(migrations.Migration):
    """Migración de datos: series FIME/DIR, FIME/SA, FIME/SADM y FIME/REC."""

    dependencies = [
        ("oficios", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(sembrar, revertir),
    ]
