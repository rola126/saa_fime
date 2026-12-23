"""Comando: deja en cero lo emitido, para pasar de las pruebas al uso real.

Borra documentos, sus PDF y fotos y los alumnos capturados; **conserva** carreras,
planes, tipos de documento (con sus campos, prefijos de folio y firmantes) y
usuarios. Como el folio se cuenta con los documentos que existen, los consecutivos
vuelven a empezar en 00001 solos.

Sin ``--confirmar`` solo muestra lo que borraría.
"""

from django.core.management.base import BaseCommand
from django.core.management.color import no_style
from django.db import connection, transaction

from constancias.models import (
    Alumno,
    ArchivoPdf,
    Carrera,
    Documento,
    FotoDocumento,
    PlanEstudios,
    TipoDocumento,
)

# De los que dependen a los que protegen: así ningún borrado choca con PROTECT.
BORRAR = (
    (FotoDocumento, "fotografías"),
    (ArchivoPdf, "archivos PDF emitidos"),
    (Documento, "documentos"),
    (Alumno, "alumnos"),
)


class Command(BaseCommand):
    """Vacía documentos y alumnos; deja intacta la configuración."""

    help = "Deja en cero los documentos y los alumnos (conserva la configuración)."

    def add_arguments(self, parser):
        """Declara las opciones."""
        parser.add_argument(
            "--confirmar",
            action="store_true",
            help="Borra de verdad. Sin esto solo se muestra lo que se borraría.",
        )

    def handle(self, *args, **options):
        """Muestra el resumen y, si se confirma, borra todo en una sola operación."""
        cuentas = {rotulo: modelo.objects.count() for modelo, rotulo in BORRAR}
        enviados = Documento.objects.filter(sincronizado__isnull=False).count()
        self.stdout.write("Se borrará:")
        for rotulo, n in cuentas.items():
            self.stdout.write(f"  - {rotulo}: {n}")
        self.stdout.write("Se conserva:")
        self.stdout.write(
            f"  - carreras: {Carrera.objects.count()}, "
            f"planes: {PlanEstudios.objects.count()}, "
            f"tipos de documento: {TipoDocumento.objects.count()} "
            "(con sus campos, prefijos de folio y firmantes)"
        )
        self.stdout.write("  - usuarios y contraseñas")
        if enviados:
            self.stdout.write(
                self.style.WARNING(
                    f"Aviso: {enviados} documento(s) ya se enviaron a la web de la "
                    "FIME con sincronizar_web; allá seguirán existiendo."
                )
            )
        if not options["confirmar"]:
            self.stdout.write(
                self.style.WARNING(
                    "No se borró nada. Los códigos QR de esos documentos dejarán de "
                    "validar. Para borrar de verdad agrega --confirmar."
                )
            )
            return

        with transaction.atomic():
            for modelo, _ in BORRAR:
                modelo.objects.all().delete()
            if connection.vendor == "sqlite":  # que los id también arranquen en 1
                with connection.cursor() as cursor:
                    for modelo, _ in BORRAR:
                        cursor.execute(
                            "DELETE FROM sqlite_sequence WHERE name = %s",
                            [modelo._meta.db_table],  # noqa: SLF001
                        )
            elif connection.vendor == "postgresql":  # lo mismo con las secuencias
                secuencias = [
                    {"table": m._meta.db_table, "column": m._meta.pk.column}  # noqa: SLF001
                    for m, _ in BORRAR
                ]
                with connection.cursor() as cursor:
                    for sql in connection.ops.sequence_reset_by_name_sql(
                        no_style(), secuencias
                    ):
                        cursor.execute(sql)
        if connection.vendor == "sqlite" and not connection.in_atomic_block:
            with connection.cursor() as cursor:
                cursor.execute("VACUUM")  # el archivo recupera el espacio de los PDF
        siguiente = {
            t.folio_prefijo: Documento.siguiente_folio(t)
            for t in TipoDocumento.objects.exclude(folio_prefijo="")
        }
        self.stdout.write(self.style.SUCCESS("Listo: la base quedó en cero."))
        self.stdout.write(
            "Los próximos folios serán: " + ", ".join(sorted(siguiente.values()))
        )
