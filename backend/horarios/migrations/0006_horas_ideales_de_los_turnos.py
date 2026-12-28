"""Los turnos, a las horas que dijo la persona: 7:00, 12:00 y 17:00.

Y ya no se anota qué materia prefiere el docente: quién la da se dice, no se elige.
"""

from django.db import migrations


def ajustar(apps, schema_editor):
    """Solo los turnos propuestos que nadie ha cambiado, y los resúmenes de antes."""
    turnos = apps.get_model("horarios", "Turno").objects
    turnos.filter(nombre="Vespertino", desde=6, hasta=12).update(desde=7, hasta=13)
    turnos.filter(nombre="Nocturno", desde=11, hasta=17).update(desde=13)
    # El de «Cómo quedó» ya no es igual; el horario armado sí se queda.
    apps.get_model("horarios", "Armado").objects.update(resultado={})


class Migration(migrations.Migration):
    dependencies = [("horarios", "0005_turnos_docencia_y_armado")]

    operations = [
        migrations.RunPython(ajustar, migrations.RunPython.noop),
        migrations.RemoveField("materiadedocente", "prefiere"),
    ]
