"""Campo «Periodo escolar»: se calcula con la fecha de expedición.

Las constancias de Estudios y de Promedio pedían el periodo escrito a mano. Ahora el
sistema lo pone: enero – junio o agosto – diciembre del año de expedición.
"""

from django.db import migrations, models

TIPOS = ["Constancia de Estudios", "Constancia de Promedio"]
CLAVE = "periodo"
# (etiqueta que traía el sistema, etiqueta nueva). Si alguien la personalizó, se respeta.
ETIQUETAS = {
    "Constancia de Estudios": (
        "Periodo escolar (ej. Agosto – diciembre 2026)",
        "Periodo escolar (se calcula con la fecha de expedición)",
    ),
    "Constancia de Promedio": (
        "Periodo escolar de las últimas calificaciones (ej. Agosto – diciembre 2026)",
        "Periodo escolar (se calcula con la fecha de expedición)",
    ),
}


def _campos(apps, tipo_actual):
    CampoTipo = apps.get_model("constancias", "CampoTipo")
    return CampoTipo.objects.filter(
        tipo_documento__nombre__in=TIPOS, clave=CLAVE, tipo=tipo_actual
    ).select_related("tipo_documento")


def calcular_periodo(apps, schema_editor):
    """El periodo de las dos constancias deja de capturarse: lo calcula el sistema."""
    for campo in _campos(apps, "texto"):
        viejo, nuevo = ETIQUETAS[campo.tipo_documento.nombre]
        campo.tipo = "periodo"
        campo.requerido = True
        campo.valor_inicial = ""
        if campo.etiqueta == viejo:
            campo.etiqueta = nuevo
        campo.save()


def volver_a_capturar(apps, schema_editor):
    """Reversa: vuelve a ser un texto que se escribe a mano."""
    for campo in _campos(apps, "periodo"):
        viejo, nuevo = ETIQUETAS[campo.tipo_documento.nombre]
        campo.tipo = "texto"
        if campo.etiqueta == nuevo:
            campo.etiqueta = viejo
        campo.save()


class Migration(migrations.Migration):
    dependencies = [
        ("constancias", "0016_tipos_sin_pago"),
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
                    (
                        "periodo",
                        "Periodo escolar (se calcula con la fecha de expedición)",
                    ),
                ],
                default="texto",
                max_length=10,
            ),
        ),
        migrations.RunPython(calcular_periodo, volver_a_capturar),
    ]
