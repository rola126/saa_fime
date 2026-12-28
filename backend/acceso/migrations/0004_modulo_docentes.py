"""«Docentes» queda encendido donde ya lo estaba «Materias y horarios»."""

from django.db import migrations


def encender(apps, schema_editor):
    estados = apps.get_model("acceso", "EstadoModulo").objects
    if estados.filter(clave="horarios", activo=True).exists():
        estados.update_or_create(clave="docentes", defaults={"activo": True})


class Migration(migrations.Migration):
    dependencies = [("acceso", "0003_quien_vio_los_datos")]

    operations = [migrations.RunPython(encender, migrations.RunPython.noop)]
