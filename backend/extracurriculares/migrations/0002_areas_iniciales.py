"""Siembra las 6 áreas oficiales de actividades extracurriculares (tope 40 h)."""

from django.db import migrations

AREAS = (
    ("salud_deporte", "Salud y Deporte", 40, 1),
    ("arte_cultura", "Arte y Cultura", 40, 2),
    ("medio_ambiente", "Medio Ambiente y Sustentabilidad", 40, 3),
    (
        "responsabilidad_social",
        "Responsabilidad Social y Derechos Humanos",
        40,
        4,
    ),
    ("academicas_formacion", "Actividades Académicas de Formación", 40, 5),
    ("investigacion_desarrollo", "Investigación y Desarrollo", 40, 6),
)


def sembrar(apps, schema_editor):
    """Crea las 6 áreas oficiales si aún no existen."""
    AreaAE = apps.get_model("extracurriculares", "AreaAE")
    for clave, nombre, tope_horas, orden in AREAS:
        AreaAE.objects.get_or_create(
            clave=clave,
            defaults={
                "nombre": nombre,
                "tope_horas": tope_horas,
                "orden": orden,
                "activa": True,
            },
        )


def revertir(apps, schema_editor):
    """Elimina solo las áreas semilla si no están en uso."""
    AreaAE = apps.get_model("extracurriculares", "AreaAE")
    claves = [a[0] for a in AREAS]
    AreaAE.objects.filter(clave__in=claves, actividades__isnull=True).delete()


class Migration(migrations.Migration):
    """Migración inicial de datos: catálogo de 6 áreas AE."""

    dependencies = [
        ("extracurriculares", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(sembrar, revertir),
    ]
