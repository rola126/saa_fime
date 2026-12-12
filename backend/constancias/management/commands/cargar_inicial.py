"""Comando: carga carreras, plantillas iniciales y, opcionalmente, el admin."""

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from constancias.models import CampoTipo, Carrera, TipoDocumento

# Carreras que la UAdeC menciona para la FIME Unidad Norte. Las DURACIONES son
# provisionales: confírmalas en el panel de administración (/admin/).
CARRERAS = [
    ("Ingeniería Mecánica Electricista", 10),
    ("Ingeniería en Mecatrónica", 9),
]

CIERRE = (
    "Se extiende la presente a petición del interesado, "
    "para los fines legales a que haya lugar."
)

T = CampoTipo.Tipo

# (nombre, cuerpo, costo, [(clave, etiqueta, tipo, opciones, requerido)])
TIPOS = [
    (
        "Constancia de Estudios",
        "A quien corresponda:\n\nPor medio de la presente se hace constar que "
        "<b>{nombre}</b>, con matrícula <b>{matricula}</b>, es alumno(a) "
        "<b>{situacion}</b> de la carrera de <b>{carrera}</b>, cursando el "
        "semestre <b>{semestre}</b> de <b>{duracion}</b> en el periodo "
        "<b>{periodo}</b>.[si:periodos_vacacionales] Periodos vacacionales: "
        "<b>{periodos_vacacionales}</b>.[/si]\n\n" + CIERRE,
        30,
        [
            ("periodo", "Periodo escolar (ej. Ago-Dic 2026)", T.TEXTO, "", True),
            ("semestre", "Semestre que cursa", T.SEMESTRE, "", True),
            ("situacion", "Situación del alumno", T.ELECCION, "regular\nirregular", True),  # noqa: E501
            ("periodos_vacacionales", "Periodos vacacionales (si aplica)", T.TEXTO, "", False),  # noqa: E501
        ],
    ),
    (
        "Constancia de Terminación de Estudios",
        "A quien corresponda:\n\nSe hace constar que <b>{nombre}</b>, con matrícula "
        "<b>{matricula}</b>, concluyó satisfactoriamente la totalidad de los "
        "créditos de la carrera de <b>{carrera}</b> ({duracion} semestres), con "
        "fecha de egreso <b>{fecha_egreso}</b>, generación <b>{generacion}</b> y "
        "un promedio general de <b>{promedio}</b>.\n\n" + CIERRE,
        100,
        [
            ("fecha_egreso", "Fecha de egreso", T.FECHA, "", True),
            ("generacion", "Generación (año en que concluyó)", T.ANIO, "", True),
            ("promedio", "Promedio general", T.NUMERO, "", True),
        ],
    ),
]  # fmt: skip


class Command(BaseCommand):
    """Crea carreras y plantillas iniciales y (opcional) el administrador."""

    help = "Crea carreras y plantillas iniciales y (opcional) el administrador."

    def add_arguments(self, parser):
        """Declara las opciones."""
        parser.add_argument("--admin-user")
        parser.add_argument("--admin-password")
        parser.add_argument(
            "--actualizar",
            action="store_true",
            help="Reescribe el texto y los campos de las plantillas iniciales "
            "(pierde ediciones hechas en el panel).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        """Crea los datos iniciales sin duplicar."""
        for nombre, duracion in CARRERAS:
            Carrera.objects.get_or_create(
                nombre=nombre, defaults={"duracion_semestres": duracion}
            )
        for nombre, cuerpo, costo, campos in TIPOS:
            tipo, creado = TipoDocumento.objects.get_or_create(
                nombre=nombre, defaults={"cuerpo": cuerpo, "costo": costo}
            )
            if not (creado or options["actualizar"]):
                continue
            tipo.cuerpo, tipo.costo = cuerpo, costo
            tipo.save()
            tipo.campos.all().delete()
            for orden, (clave, etiqueta, tp, opciones, requerido) in enumerate(campos):
                CampoTipo.objects.create(
                    tipo_documento=tipo,
                    clave=clave,
                    etiqueta=etiqueta,
                    tipo=tp,
                    opciones=opciones,
                    requerido=requerido,
                    orden=orden,
                )
        if options["admin_user"] and options["admin_password"]:
            User.objects.create_superuser(
                options["admin_user"], password=options["admin_password"]
            )
        self.stdout.write(self.style.SUCCESS("Datos iniciales listos."))
