"""«A quien corresponda» de la Constancia de Estudios pasa a ser un campo opcional.

Solo se toca el encabezado de la plantilla (el resto del texto, aunque se haya
editado, se conserva) y los documentos ya emitidos no cambian: al no traer el
campo se imprimen con su valor inicial, igual que cuando se expidieron.
"""

from django.db import migrations

TIPO = "Constancia de Estudios"
ANTES = "A quien corresponda:\n\n"
DESPUES = "[si:dirigida_a]{dirigida_a}:\n\n[/si]"


def volver_opcional(apps, schema_editor):
    """Cambia el encabezado fijo por el campo opcional ``dirigida_a``."""
    Tipo = apps.get_model("constancias", "TipoDocumento")
    Campo = apps.get_model("constancias", "CampoTipo")
    for tipo in Tipo.objects.filter(nombre=TIPO, cuerpo__startswith=ANTES):
        tipo.cuerpo = DESPUES + tipo.cuerpo[len(ANTES) :]
        tipo.save(update_fields=["cuerpo"])
        if Campo.objects.filter(tipo_documento=tipo, clave="dirigida_a").exists():
            continue
        for campo in Campo.objects.filter(tipo_documento=tipo):
            campo.orden += 1
            campo.save(update_fields=["orden"])
        Campo.objects.create(
            tipo_documento=tipo,
            clave="dirigida_a",
            etiqueta="Dirigida a (borra el texto para omitirlo)",
            tipo="texto",
            requerido=False,
            valor_inicial="A quien corresponda",
            orden=0,
        )


def volver_fijo(apps, schema_editor):
    """Reversa: el encabezado vuelve a ser fijo y se quita el campo."""
    Tipo = apps.get_model("constancias", "TipoDocumento")
    Campo = apps.get_model("constancias", "CampoTipo")
    for tipo in Tipo.objects.filter(nombre=TIPO, cuerpo__startswith=DESPUES):
        tipo.cuerpo = ANTES + tipo.cuerpo[len(DESPUES) :]
        tipo.save(update_fields=["cuerpo"])
        Campo.objects.filter(tipo_documento=tipo, clave="dirigida_a").delete()


class Migration(migrations.Migration):
    dependencies = [("constancias", "0004_valor_inicial_de_campos")]

    operations = [migrations.RunPython(volver_opcional, volver_fijo)]
