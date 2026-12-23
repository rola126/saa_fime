"""Periodos vacacionales que define el administrador.

El campo «periodos_vacacionales» de la Constancia de Estudios se escribía a mano; ahora
sale de los periodos que el administrador registra y valida.
"""

from django.db import migrations, models

CLAVE = "periodos_vacacionales"
# (etiqueta que traía el sistema, etiqueta nueva). Si alguien la personalizó, se respeta.
ETIQUETAS = (
    "Periodo vacacional, si aplica (ej. del 20 de diciembre de 2026 al 4 de enero de 2027)",
    "Periodo vacacional (lo define el administrador)",
)


def _cambiar(apps, de, a, etiqueta_de, etiqueta_a):
    CampoTipo = apps.get_model("constancias", "CampoTipo")
    for campo in CampoTipo.objects.filter(clave=CLAVE, tipo=de):
        campo.tipo = a
        campo.requerido = False
        campo.valor_inicial = ""
        if campo.etiqueta == etiqueta_de:
            campo.etiqueta = etiqueta_a
        campo.save()


def automatico(apps, schema_editor):
    """Deja de capturarse: lo pone el sistema."""
    viejo, nuevo = ETIQUETAS
    _cambiar(apps, "texto", "vacaciones", viejo, nuevo)


def volver_a_capturar(apps, schema_editor):
    """Reversa: vuelve a ser un texto que se escribe a mano."""
    viejo, nuevo = ETIQUETAS
    _cambiar(apps, "vacaciones", "texto", nuevo, viejo)


class Migration(migrations.Migration):
    dependencies = [
        ("constancias", "0018_padron_de_estudiantes"),
    ]

    operations = [
        migrations.CreateModel(
            name="PeriodoVacacional",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("inicio", models.DateField(verbose_name="primer día")),
                ("fin", models.DateField(verbose_name="último día")),
                ("validado", models.BooleanField(default=False)),
            ],
            options={
                "verbose_name": "periodo vacacional",
                "verbose_name_plural": "periodos vacacionales",
                "ordering": ["inicio"],
            },
        ),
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
                    ("promedio", "Promedio (de 0 a 100, hasta 2 decimales)"),
                    ("anio", "Año (4 dígitos)"),
                    ("eleccion", "Elegir de una lista"),
                    ("semestre", "Semestre (1 hasta la duración de la carrera)"),
                    (
                        "periodo",
                        "Periodo escolar (se calcula con la fecha de expedición)",
                    ),
                    ("vacaciones", "Periodo vacacional (lo define el administrador)"),
                ],
                default="texto",
                max_length=10,
            ),
        ),
        migrations.RunPython(automatico, volver_a_capturar),
    ]
