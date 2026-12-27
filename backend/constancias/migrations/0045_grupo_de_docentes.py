"""El grupo de los docentes: solo reportan fallas y piden limpieza."""

from django.db import migrations


def crear(apps, schema_editor):
    """Si el administrador ya hizo uno con ese nombre, se queda como lo dejó."""
    grupos = apps.get_model("constancias", "GrupoPermisos").objects
    if not grupos.filter(nombre__iexact="Docentes").exists():
        grupos.create(nombre="Docentes", usa_mantenimiento=True)


class Migration(migrations.Migration):
    dependencies = [("constancias", "0044_ver_las_cuentas")]

    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
