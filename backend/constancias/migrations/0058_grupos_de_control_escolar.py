"""Los grupos que cambian la carrera de los alumnos."""

from django.db import migrations


def crear(apps, schema_editor):
    """Si ya había uno con ese nombre, conserva lo suyo y se le agrega esto."""
    grupos = apps.get_model("constancias", "GrupoPermisos").objects
    for nombre in ("Control Escolar", "Secretaría Académica"):
        grupo = grupos.filter(nombre__iexact=nombre).first()
        if grupo is None:
            grupo = grupos.create(nombre=nombre)
        grupo.usa_tramites = grupo.cambia_carreras = True
        grupo.save(update_fields=["usa_tramites", "cambia_carreras"])


class Migration(migrations.Migration):
    dependencies = [("constancias", "0057_cambiar_carreras")]

    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
