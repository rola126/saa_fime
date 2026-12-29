"""Siembra los 8 grupos óptimos nuevos sin alterar los 5 ya existentes."""

from django.db import migrations

GRUPOS_NUEVOS = (
    (
        "Dirección",
        (
            "usa_tablero",
            "usa_tramites",
            "ve_todo",
            "ve_reportes",
            "usa_pagos",
            "ve_cuentas",
            "usa_contabilidad",
            "autoriza_contabilidad",
            "usa_compras",
            "autoriza_compras",
            "usa_oficios",
            "maneja_oficios",
            "usa_comunicacion",
            "publica_comunicacion",
            "usa_docentes",
            "ve_docentes",
            "usa_horarios",
            "usa_atencion",
            "usa_mantenimiento",
            "usa_reservas",
            "usa_extracurriculares",
            "usa_cursos",
            "usa_badges",
        ),
    ),
    (
        "Secretario Administrativo",
        (
            "usa_pagos",
            "pone_plazo",
            "pone_precios",
            "ve_cuentas",
            "usa_compras",
            "autoriza_compras",
            "usa_contabilidad",
            "autoriza_contabilidad",
            "usa_oficios",
            "maneja_oficios",
            "usa_tablero",
            "usa_reservas",
            "maneja_reservas",
            "usa_capacitacion",
            "usa_mantenimiento",
            "usa_comunicacion",
            "publica_comunicacion",
            "usa_tramites",
            "ve_todo",
            "ve_reportes",
            "empleados",
        ),
    ),
    (
        "Caja",
        (
            "usa_pagos",
            "confirma_pagos",
            "usa_tramites",
            "registra_pagos",
            "usa_mantenimiento",
            "usa_comunicacion",
        ),
    ),
    (
        "Contabilidad y Compras",
        (
            "usa_pagos",
            "concilia_pagos",
            "usa_compras",
            "maneja_compras",
            "usa_contabilidad",
            "maneja_contabilidad",
            "usa_mantenimiento",
            "usa_comunicacion",
            "usa_oficios",
        ),
    ),
    (
        "Coordinación de Carrera",
        (
            "usa_horarios",
            "arma_horarios",
            "usa_docentes",
            "ve_docentes",
            "coordina_docentes",
            "lleva_asistencia",
            "usa_extracurriculares",
            "coordina_extracurriculares",
            "usa_reservas",
            "usa_comunicacion",
            "publica_comunicacion",
            "usa_mantenimiento",
            "usa_compras",
            "usa_oficios",
            "usa_atencion",
            "atiende_atencion",
        ),
    ),
    (
        "Vinculación y Cursos",
        (
            "usa_evidencias",
            "ve_evidencias",
            "usa_cursos",
            "maneja_cursos",
            "usa_badges",
            "maneja_badges",
            "usa_capacitacion",
            "maneja_capacitacion",
            "usa_pagos",
            "usa_comunicacion",
            "publica_comunicacion",
            "usa_reservas",
            "usa_mantenimiento",
            "usa_oficios",
        ),
    ),
    (
        "Talleres y Laboratorios",
        (
            "usa_laboratorios",
            "maneja_laboratorios",
            "usa_mantenimiento",
            "usa_compras",
            "usa_reservas",
            "usa_comunicacion",
        ),
    ),
    (
        "Protección de Datos",
        (
            "usa_privacidad",
            "usa_mantenimiento",
            "usa_comunicacion",
            "usa_oficios",
        ),
    ),
)


def crear_faltantes(apps, schema_editor):
    """Crea únicamente los grupos nuevos que no existan aún por nombre."""
    grupos = apps.get_model("constancias", "GrupoPermisos").objects
    for nombre, permisos in GRUPOS_NUEVOS:
        if not grupos.filter(nombre__iexact=nombre).exists():
            grupos.create(nombre=nombre, **dict.fromkeys(permisos, True))


class Migration(migrations.Migration):
    dependencies = [("constancias", "0060_modulo_docentes")]

    operations = [migrations.RunPython(crear_faltantes, migrations.RunPython.noop)]
