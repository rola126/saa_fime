"""Dos grupos para empezar; el administrador los cambia o los borra."""

from django.db import migrations

SECRETARIAS = [
    "usa_tramites",
    "todos_los_documentos",
    "puede_cancelar",
    "ve_todo",
    "ve_reportes",
    "usa_mantenimiento",
]
MANTENIMIENTO = ["usa_mantenimiento", "mantenimiento"]


def crear(apps, schema_editor):
    """Quien emite documentos y reporta fallas, y quien solo atiende fallas."""
    grupos = apps.get_model("constancias", "GrupoPermisos").objects
    grupos.create(nombre="Secretarias", **dict.fromkeys(SECRETARIAS, True))
    grupos.create(nombre="Mantenimiento", **dict.fromkeys(MANTENIMIENTO, True))


class Migration(migrations.Migration):

    dependencies = [("constancias", "0029_grupos_de_permisos")]

    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
