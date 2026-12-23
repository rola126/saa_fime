"""Cada documento guarda el nombre con que salió, y la de promedio cambia de nombre.

El nombre del tipo es parte del sello: sin guardarlo aparte, renombrar un tipo hacía
que sus documentos ya emitidos salieran como «alterados» al verificarlos.
"""

from django.db import migrations, models

VIEJO = "Constancia de Promedio"
NUEVO = "Constancia de Estudios con Promedio"


def anotar_y_renombrar(apps, schema_editor):
    """Primero se anota el nombre actual en lo ya emitido; después se renombra."""
    TipoDocumento = apps.get_model("constancias", "TipoDocumento")
    Documento = apps.get_model("constancias", "Documento")
    for tipo in TipoDocumento.objects.all():
        Documento.objects.filter(tipo=tipo, tipo_nombre="").update(
            tipo_nombre=tipo.nombre
        )
    if not TipoDocumento.objects.filter(nombre=NUEVO).exists():
        TipoDocumento.objects.filter(nombre=VIEJO).update(nombre=NUEVO)


def devolver(apps, schema_editor):
    """Reversa: el tipo recupera su nombre anterior."""
    TipoDocumento = apps.get_model("constancias", "TipoDocumento")
    TipoDocumento.objects.filter(nombre=NUEVO).update(nombre=VIEJO)


class Migration(migrations.Migration):
    dependencies = [
        ("constancias", "0021_quitar_firmante_escrito"),
    ]

    operations = [
        migrations.AddField(
            model_name="documento",
            name="tipo_nombre",
            field=models.CharField(blank=True, editable=False, max_length=120),
        ),
        migrations.RunPython(anotar_y_renombrar, devolver),
    ]
