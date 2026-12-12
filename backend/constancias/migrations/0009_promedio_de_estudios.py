"""Campo «Promedio» (0 a 100, dos decimales) y la Constancia de Promedio."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("constancias", "0008_numero_de_tipo"),
    ]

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
                    ("promedio", "Promedio (de 0 a 100, hasta 2 decimales)"),
                    ("anio", "Año (4 dígitos)"),
                    ("eleccion", "Elegir de una lista"),
                    ("semestre", "Semestre (1 hasta la duración de la carrera)"),
                ],
                default="texto",
                max_length=10,
            ),
        ),
    ]
