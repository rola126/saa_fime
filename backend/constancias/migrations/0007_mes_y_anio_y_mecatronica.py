"""Campo «Mes y año» y la carrera «Ingeniería Mecatrónica» (antes «en Mecatrónica»)."""

from django.db import migrations, models

ANTES = "Ingeniería en Mecatrónica"
DESPUES = "Ingeniería Mecatrónica"


def _renombrar(apps, viejo, nuevo):
    Carrera = apps.get_model("constancias", "Carrera")
    Alumno = apps.get_model("constancias", "Alumno")
    if Carrera.objects.filter(nombre=nuevo).exists():
        return  # ya existe con el nombre nuevo: no se mezclan carreras
    Carrera.objects.filter(nombre=viejo).update(nombre=nuevo)
    Alumno.objects.filter(carrera=viejo).update(carrera=nuevo)


def renombrar_carrera(apps, schema_editor):
    """Mecatrónica pasa a llamarse «Ingeniería Mecatrónica» (también en los alumnos)."""
    _renombrar(apps, ANTES, DESPUES)


def restaurar_carrera(apps, schema_editor):
    """Reversa: vuelve al nombre anterior."""
    _renombrar(apps, DESPUES, ANTES)


class Migration(migrations.Migration):
    dependencies = [("constancias", "0006_validacion_digital")]

    operations = [
        migrations.AlterField(
            model_name="campotipo",
            name="tipo",
            field=models.CharField(
                choices=[
                    ("texto", "Texto corto"),
                    ("parrafo", "Párrafo"),
                    ("fecha", "Fecha"),
                    ("mes_anio", "Mes y año"),
                    ("numero", "Número"),
                    ("anio", "Año (4 dígitos)"),
                    ("eleccion", "Elegir de una lista"),
                    ("semestre", "Semestre (1 hasta la duración de la carrera)"),
                ],
                default="texto",
                max_length=10,
            ),
        ),
        migrations.RunPython(renombrar_carrera, restaurar_carrera),
    ]
