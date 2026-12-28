"""El permiso ya no es solo de la carrera: también del estado del alumno."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("constancias", "0058_grupos_de_control_escolar")]

    operations = [
        migrations.RenameField(modelo, "cambia_carreras", "lleva_alumnos")
        for modelo in ("grupopermisos", "permisos")
    ]
