"""Siembra los 4 espacios y recursos iniciales para empezar a probar Reservas."""

from django.db import migrations

RECURSOS = (
    ("Auditorio FIME", "espacio", "Edificio principal", 200, True),
    ("Sala de juntas Dirección", "espacio", "Dirección", 20, True),
    ("Proyector portátil 1", "equipo", "Audiovisual", None, True),
    ("Equipo de sonido portátil", "equipo", "Audiovisual", None, True),
)


def sembrar(apps, schema_editor):
    """Crea los recursos iniciales si aún no existen."""
    Recurso = apps.get_model("reservas", "Recurso")
    for nombre, tipo, ubicacion, capacidad, requiere in RECURSOS:
        Recurso.objects.get_or_create(
            nombre=nombre,
            defaults={
                "tipo": tipo,
                "ubicacion": ubicacion,
                "capacidad": capacidad,
                "requiere_autorizacion": requiere,
                "activo": True,
            },
        )


def revertir(apps, schema_editor):
    """Elimina los recursos semilla si no tienen reservas asociadas."""
    Recurso = apps.get_model("reservas", "Recurso")
    nombres = [r[0] for r in RECURSOS]
    Recurso.objects.filter(nombre__in=nombres, reservas__isnull=True).delete()


class Migration(migrations.Migration):
    """Migración de datos: espacios y equipos iniciales."""

    dependencies = [
        ("reservas", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(sembrar, revertir),
    ]
