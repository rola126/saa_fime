"""Siembra 9 rubros contables iniciales (4100-4300, 5100-5600) y 6 centros de costo."""

from django.db import migrations

RUBROS = (
    ("4100", "Cuotas internas y trámites", "ingreso", 1),
    ("4200", "Servicios, cursos y materias con costo", "ingreso", 2),
    ("4300", "Otros ingresos propios", "ingreso", 3),
    ("5100", "Materiales y suministros", "egreso", 1),
    ("5200", "Mantenimiento y talleres", "egreso", 2),
    ("5300", "Servicios generales y suscripciones", "egreso", 3),
    ("5400", "Comisiones bancarias", "egreso", 4),
    ("5500", "Viáticos y eventos académicos", "egreso", 5),
    ("5600", "Equipamiento y mobiliario", "egreso", 6),
)

CENTROS = (
    ("DIR", "Dirección", 1),
    ("SA", "Secretaría Académica", 2),
    ("SADM", "Secretaría Administrativa", 3),
    ("TALLERES", "Talleres", 4),
    ("LABS", "Laboratorios", 5),
    ("ACADEMIA", "Academias", 6),
)


def sembrar(apps, schema_editor):
    """Crea rubros y centros de costo iniciales si no existen."""
    Rubro = apps.get_model("contabilidad", "Rubro")
    CentroCosto = apps.get_model("contabilidad", "CentroCosto")
    for codigo, nombre, tipo, orden in RUBROS:
        Rubro.objects.get_or_create(
            codigo=codigo,
            defaults={"nombre": nombre, "tipo": tipo, "orden": orden, "activo": True},
        )
    for clave, nombre, orden in CENTROS:
        CentroCosto.objects.get_or_create(
            clave=clave,
            defaults={"nombre": nombre, "orden": orden, "activo": True},
        )


def revertir(apps, schema_editor):
    """Elimina solo los catálogos semilla sin movimientos asociados."""
    Rubro = apps.get_model("contabilidad", "Rubro")
    CentroCosto = apps.get_model("contabilidad", "CentroCosto")
    Rubro.objects.filter(
        codigo__in=[r[0] for r in RUBROS],
        conceptos__isnull=True,
        ordenes__isnull=True,
        gastos__isnull=True,
    ).delete()
    CentroCosto.objects.filter(
        clave__in=[c[0] for c in CENTROS],
        ordenes__isnull=True,
        gastos__isnull=True,
    ).delete()


class Migration(migrations.Migration):
    """Migración de datos: plan inicial de rubros y centros de costo."""

    dependencies = [
        ("contabilidad", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(sembrar, revertir),
    ]
