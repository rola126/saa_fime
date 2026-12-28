"""Comando: deja en cero lo emitido, para pasar de las pruebas al uso real.

Borra documentos, sus PDF y fotos, las fichas de pago, las solicitudes y órdenes de
compra con sus facturas y pagos, los alumnos capturados y los grupos con sus
docentes; **conserva** carreras, planes con sus materias, productos y servicios, tipos
de documento (con sus campos, prefijos de folio y firmantes) y usuarios. Como el folio
se cuenta con los documentos que existen, los consecutivos vuelven a empezar en 00001
solos.

Sin ``--confirmar`` solo muestra lo que borraría.
"""

from django.core.management.base import BaseCommand
from django.core.management.color import no_style
from django.db import connection, transaction

from atencion.models import Caso, RespuestaCaso
from badges.models import Credencial
from compras.models import Complemento, Egreso, Factura, Orden, Requisicion, Salida
from constancias.models import (
    Alumno,
    ArchivoPdf,
    Carrera,
    Documento,
    FotoDocumento,
    PlanEstudios,
    TipoDocumento,
)
from contabilidad.models import CierreMensual, ClasificacionOrden, GastoDirecto
from cursos.models import (
    AsistenciaSesion,
    AvanceLeccion,
    AvisoCurso,
    CodigoRecuperacionCurso,
    CuentaExterna,
    EntregaCurso,
    InscripcionCurso,
    IntentoEvaluacion,
    MensajeCurso,
    SesionCurso,
)
from evidencias.models import Evidencia
from extracurriculares.models import (
    ActividadAE,
    AsistenciaAE,
    InscripcionAE,
    LiberacionAE,
    SesionAE,
)
from horarios.models import (
    Armado,
    Asistente,
    Clase,
    ClaseDelDia,
    DiaDeClases,
    DiasDeClase,
    Encuesta,
    Grupo,
    Hora,
    HoraPlaneada,
    Justificacion,
    Planeacion,
    PlazoDePlaneacion,
    Registro,
    Respuesta,
    Reunion,
)
from laboratorios.models import Prestamo
from oficios.models import Acuerdo, ArchivoPdfOficio, Minuta, Oficio, OficioFirmante
from pagos.models import (
    Adeudo,
    CuentaRevisada,
    Deposito,
    Ficha,
    FotoTicket,
    Pago,
    ReciboOficial,
    Tercero,
)
from reservas.models import Reserva
from solicitudes.models import Cuenta, Solicitud

# De los que dependen a los que protegen: así ningún borrado choca con PROTECT.
BORRAR = (
    (AsistenciaSesion, "asistencias por sesión de cursos"),
    (SesionCurso, "sesiones de cursos"),
    (MensajeCurso, "mensajes y dudas de cursos"),
    (AvisoCurso, "avisos de cursos"),
    (AvanceLeccion, "avances de lecciones de cursos"),
    (IntentoEvaluacion, "intentos de evaluación de cursos"),
    (EntregaCurso, "entregas de proyectos de cursos"),
    (InscripcionCurso, "inscripciones a cursos y diplomados"),
    (CodigoRecuperacionCurso, "códigos de recuperación de cursos"),
    (CuentaExterna, "cuentas externas de cursos"),
    (FotoTicket, "fotos de tickets"),
    (GastoDirecto, "gastos directos y comisiones"),
    (CierreMensual, "cierres mensuales contables"),
    (Salida, "pagos que salieron del banco"),
    (Deposito, "depósitos del banco"),
    (ReciboOficial, "recibos oficiales"),
    (Pago, "pagos validados"),
    (Ficha, "fichas de pago"),
    (Respuesta, "respuestas a la encuesta de materias"),
    (Adeudo, "adeudos"),
    (CuentaRevisada, "cuentas revisadas"),
    (Egreso, "pagos a proveedores"),
    (Complemento, "complementos de pago"),
    (Factura, "facturas de proveedores"),
    (ClasificacionOrden, "clasificaciones contables de órdenes"),
    (Orden, "órdenes de compra"),
    (Requisicion, "solicitudes de compra"),
    (Tercero, "clientes sin matrícula y proveedores"),
    (Solicitud, "solicitudes en línea"),
    (Cuenta, "cuentas de alumnos"),
    (FotoDocumento, "fotografías"),
    (ArchivoPdf, "archivos PDF emitidos"),
    (Documento, "documentos"),
    (Prestamo, "préstamos de laboratorios"),
    (RespuestaCaso, "respuestas de atención"),
    (Caso, "casos de atención"),
    (AsistenciaAE, "asistencias de extracurriculares"),
    (InscripcionAE, "inscripciones de extracurriculares"),
    (SesionAE, "sesiones de extracurriculares"),
    (ActividadAE, "actividades extracurriculares"),
    (LiberacionAE, "liberaciones AE"),
    (ClaseDelDia, "clases para la asistencia"),
    (DiaDeClases, "días de clase con asistencia"),
    (DiasDeClase, "periodos con asistencia"),
    (Registro, "registros de asistencia"),
    (Justificacion, "justificaciones de docentes"),
    (Asistente, "asistencias a reuniones de academia"),
    (Reunion, "reuniones de academia"),
    (Acuerdo, "acuerdos de minutas"),
    (Minuta, "minutas de juntas"),
    (ArchivoPdfOficio, "PDFs congelados de oficios"),
    (OficioFirmante, "firmantes de oficios"),
    (Oficio, "oficios"),
    (Reserva, "reservas de espacios y recursos"),
    (Credencial, "insignias digitales emitidas"),
    (Alumno, "alumnos"),
    (Evidencia, "evidencias de PTC"),
    (HoraPlaneada, "horas de clase planeadas"),
    (Planeacion, "cartas descriptivas"),
    (PlazoDePlaneacion, "plazos para planear"),
    (Armado, "horarios armados"),
    (Hora, "horas de clase"),
    (Clase, "materias con docente"),
    (Grupo, "grupos del semestre"),
    (Encuesta, "encuestas de materias"),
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
            # Que los id también arranquen en 1.
            secuencias = [
                {"table": m._meta.db_table, "column": m._meta.pk.column}  # noqa: SLF001
                for m, _ in BORRAR
            ]
            with connection.cursor() as cursor:
                for sql in connection.ops.sequence_reset_by_name_sql(
                    no_style(), secuencias
                ):
                    cursor.execute(sql)
        siguiente = {
            t.folio_prefijo: Documento.siguiente_folio(t)
            for t in TipoDocumento.objects.exclude(folio_prefijo="")
        }
        self.stdout.write(self.style.SUCCESS("Listo: la base quedó en cero."))
        self.stdout.write(
            "Los próximos folios serán: " + ", ".join(sorted(siguiente.values()))
        )
