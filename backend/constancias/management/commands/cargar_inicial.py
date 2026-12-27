"""Comando: carga carreras, plantillas iniciales y, opcionalmente, el admin."""

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from constancias.models import CampoTipo, Carrera, PlanEstudios, Puesto, TipoDocumento

# (nombre, siglas, [(clave del plan, semestres)]). Datos dados por la FIME.
# Los planes que ya no reciben alumnos nuevos siguen activos mientras haya
# alumnos en curso; se desactivan en el panel (/admin/) cuando ya no tengan.
CARRERAS = [
    ("Ingeniería Mecánica Electricista", "IME", [("966", 10), ("A05", 9)]),
    ("Ingeniería Biomédica", "IB", [("937", 10), ("A33", 9)]),
    ("Ingeniería en Sistemas Computacionales", "ISC", [("682", 10), ("A14", 9)]),
    ("Ingeniería Mecatrónica", "IMTC", [("A34", 9)]),
    ("Ingeniería en Electrónica Industrial", "IEI", [("957", 10)]),
]

T = CampoTipo.Tipo

# (nombre, cuerpo,
#  [(clave, etiqueta, tipo, opciones, requerido[, valor inicial])][, extras])
# extras: valores opcionales del tipo (formato, folio_prefijo, acepta_planes_inactivos,
# lleva_pago, activo) y «firma»: el puesto que firma si no es el Director. Los nombres
# se capturan en Administración → Puestos y firmas; actualizar plantillas no los toca.
TIPOS = [
    (
        "Constancia de Estudios",
        "[si:dirigida_a]<b>{dirigida_a}:</b>\n\n[/si]"
        "La {institucion}, a través de la {dependencia}, {unidad}, hace constar que "
        "el(la) estudiante:\n\n"
        "> {nombre}\n> Matrícula: {matricula}\n\n"
        "Se encuentra registrado(a) en esta institución de educación superior, "
        "conforme a la siguiente información académica:\n\n"
        "| Programa académico | {carrera} |\n"
        "| Nivel educativo | Licenciatura |\n"
        "| Plan curricular | {plan} |\n"
        "| Semestre académico | {semestre}.º de {duracion} |\n"
        "| Periodo académico de referencia | {periodo} |\n"
        "| Situación académica | {situacion} |\n\n"
        "[si:periodos_vacacionales]# Receso vacacional institucional\n\n"
        "De acuerdo con el calendario escolar, el periodo vacacional comprende "
        "<b>{periodos_vacacionales}</b>.\n\n[/si]"
        "La presente constancia se expide a solicitud del(la) interesado(a), "
        "para los fines que a su derecho convengan.",
        [
            ("dirigida_a", "Dirigida a (borra el texto para omitirlo)", T.TEXTO, "", False, "A quien corresponda"),  # noqa: E501
            ("periodo", "Periodo escolar (se calcula con la fecha de expedición)", T.PERIODO, "", True),  # noqa: E501
            ("semestre", "Semestre que cursa", T.SEMESTRE, "", True),
            ("situacion", "Situación académica", T.ELECCION, "regular\nirregular", True),  # noqa: E501
            ("periodos_vacacionales", "Periodo vacacional (lo define el administrador)", T.VACACIONES, "", False),  # noqa: E501
        ],
    ),
    (
        "Constancia de Terminación de Estudios",
        "La {institucion}, a través de la {dependencia}, {unidad}, hace constar que "
        "el(la) estudiante:\n\n"
        "> {nombre}\n> Matrícula: {matricula}\n\n"
        "Concluyó satisfactoriamente la totalidad de los créditos de su plan de "
        "estudios, conforme a la siguiente información académica:\n\n"
        "| Programa académico | {carrera} |\n"
        "| Nivel educativo | Licenciatura |\n"
        "| Plan curricular | {plan} ({duracion} semestres) |\n"
        "| Fecha de egreso | {fecha_egreso} |\n"
        "| Promedio general | {promedio} |\n\n"
        "La presente constancia se expide a solicitud del(la) interesado(a), "
        "para los fines que a su derecho convengan.",
        [
            ("fecha_egreso", "Mes y año de egreso", T.MES_ANIO, "", True),
            ("promedio", "Promedio general", T.NUMERO, "", True),
        ],
        # Los egresados de planes ya cerrados también piden su constancia.
        {"acepta_planes_inactivos": True},
    ),
    (
        "Constancia de Estudios con Promedio",
        "La {institucion}, a través de la {dependencia}, {unidad}, hace constar que "
        "el(la) estudiante:\n\n"
        "> {nombre}\n> Matrícula: {matricula}\n\n"
        "Se encuentra registrado(a) en esta institución de educación superior y, "
        "conforme a su historial académico, cuenta con el siguiente "
        "aprovechamiento:\n\n"
        "| Programa académico | {carrera} |\n"
        "| Nivel educativo | Licenciatura |\n"
        "| Plan curricular | {plan} |\n"
        "| Semestre académico | {semestre}.º de {duracion} |\n"
        "| Calificaciones registradas hasta | {periodo} |\n"
        "| Promedio general | {promedio} (escala de 0 a 100) |\n\n"
        "La presente constancia se expide a solicitud del(la) interesado(a), "
        "para los fines que a su derecho convengan.",
        [
            ("periodo", "Periodo escolar (se calcula con la fecha de expedición)", T.PERIODO, "", True),  # noqa: E501
            ("semestre", "Semestre que cursa", T.SEMESTRE, "", True),
            ("promedio", "Promedio general (de 0 a 100)", T.PROMEDIO, "", True),
        ],
    ),
    (
        "Justificante de Faltas",
        "La {dependencia}, {unidad}, justifica las faltas del(la) estudiante:\n\n"
        "> {nombre}\n> Matrícula: {matricula} · {carrera}\n\n"
        "! Faltas justificadas | {rango_fechas}\n"
        "! Motivo | {motivo}"
        "[si:comprobante]\n! Documento presentado | {comprobante}[/si]\n\n"
        "Se expide a solicitud del(la) interesado(a).",
        [
            ("fecha_inicio", "Primer día de inasistencia", T.FECHA, "", True),
            ("fecha_fin", "Último día (déjalo vacío si fue un solo día)", T.FECHA, "", False),  # noqa: E501
            ("motivo", "Motivo", T.ELECCION, "Salud\nFamiliar\nActividad académica o institucional\nTrámite oficial\nCausa de fuerza mayor", True),  # noqa: E501
            ("comprobante", "Documento que presentó, si aplica (ej. constancia médica)", T.TEXTO, "", False),  # noqa: E501
        ],
        {
            "formato": TipoDocumento.Formato.SENCILLO,
            "lleva_pago": False,  # siempre es gratis: no se pide el pago al emitir
            # Consecutivo propio, independiente del de Secretaría Académica (SACAD).
            "folio_prefijo": "CE",
            # Firma Control Escolar, no el Director. Mientras no se capture su nombre
            # en el sistema, la hoja imprime solo el puesto.
            "firma": f"Control Escolar de la {settings.DEPENDENCIA}, "
            f"{settings.UNIDAD}",
        },
    ),
    (
        "Constancia Laboral",
        "[si:dirigida_a]<b>{dirigida_a}:</b>\n\n[/si]"
        "La {institucion}, a través de la {dependencia}, {unidad}, hace constar que "
        "labora en esta Facultad:\n\n"
        "> {nombre}\n> Expediente: {expediente}\n\n"
        "[si:puesto]| Puesto | {puesto} |[/si]"
        "[si:fecha_ingreso]\n| Fecha de ingreso | {fecha_ingreso} |[/si]"
        "[si:fecha_relacion_laboral]\n| Inicio de relación laboral | "
        "{fecha_relacion_laboral} |[/si]"
        "[si:antiguedad]\n| Antigüedad | {antiguedad} |[/si]"
        "[si:contratacion]\n| Tipo de contratación | {contratacion} |[/si]"
        "[si:horario]\n| Horario | {horario} |[/si]"
        "[si:sueldo]\n| Sueldo mensual bruto | {sueldo} |[/si]\n\n"
        "Se expide la presente a solicitud de la persona interesada, para los fines que "  # noqa: E501
        "a su derecho convengan.",
        [
            ("dirigida_a", "Dirigida a (déjalo vacío si no va dirigida a nadie)", T.TEXTO, "", False, "A quien corresponda"),  # noqa: E501
            ("contratacion", "Tipo de contratación", T.TEXTO, "", False),
            ("horario", "Horario", T.TEXTO, "", False),
            ("sueldo", "Sueldo mensual bruto", T.TEXTO, "", False),
        ],
        {
            "para_empleados": True,
            "lleva_validacion": False,
            "lleva_pago": False,
        },
    ),
    (
        "Oficio de Comisión",
        "<b>{nombre}</b>\n[si:puesto]{puesto}\n[/si]Expediente: {expediente}\n"
        "<b>PRESENTE.</b>\n\n"
        "Por medio del presente se le comisiona, en representación de la {dependencia}, "  # noqa: E501
        "{unidad}, para atender lo siguiente:\n\n"
        "| Comisión | {actividad} |\n"
        "| Lugar | {lugar} |\n"
        "| Fecha | {rango_fechas} |"
        "[si:hora]\n| Hora | {hora} |[/si]"
        "[si:apoyos]\n| Apoyos | {apoyos} |[/si]\n\n"
        "Al concluir, le solicito entregar un informe de las actividades realizadas.\n\n"  # noqa: E501
        "Sin otro particular, reciba un cordial saludo.",
        [
            ("actividad", "Comisión o actividad", T.PARRAFO, "", True),
            ("lugar", "Lugar", T.TEXTO, "", True),
            ("fecha_inicio", "Primer día", T.FECHA, "", True),
            ("fecha_fin", "Último día (déjalo vacío si es un solo día)", T.FECHA, "", False),  # noqa: E501
            ("hora", "Hora o horario (si aplica)", T.TEXTO, "", False),
            ("apoyos", "Apoyos (transporte, hospedaje o viáticos)", T.TEXTO, "", False),
            # El PDF la pone debajo de la firma, como «c.c.p.».
            ("copias", "Con copia para (c.c.p.)", T.PARRAFO, "", False),
        ],
        {
            "para_empleados": True,
            "lleva_validacion": False,
            "lleva_pago": False,
        },
    ),
    (
        "Constancia de Pago",
        "La {institucion}, a través de la {dependencia}, {unidad}, hace constar que "
        "el(la) estudiante:\n\n"
        "> {nombre}\n> Matrícula: {matricula}\n\n"
        "Realizó el siguiente pago, que consta en los registros de esta Facultad:\n\n"
        "| Programa académico | {carrera} |\n"
        "| Concepto | {concepto} |\n"
        "| Monto | {monto} |\n"
        "| Fecha de pago | {fecha_pago} |\n"
        "| Folio del recibo | {recibo_pago} |\n\n"
        "La presente constancia se expide a solicitud del(la) interesado(a), "
        "para los fines que a su derecho convengan.",
        [
            ("concepto", "Concepto (ej. Inscripción, examen extraordinario)", T.TEXTO, "", True),  # noqa: E501
            ("monto", "Monto (ej. $1,250.00 M.N.)", T.TEXTO, "", True),
            ("fecha_pago", "Fecha de pago", T.FECHA, "", True),
            ("recibo_pago", "Folio del recibo", T.TEXTO, "", True),
        ],
        # Nace apagada: el administrador revisa el texto y la enciende.
        {"activo": False},
    ),
    (
        "Constancia de No Adeudo",
        "La {institucion}, a través de la {dependencia}, {unidad}, hace constar que "
        "el(la) egresado(a):\n\n"
        "> {nombre}\n> Matrícula: {matricula}\n\n"
        "No tiene adeudos con esta Facultad a la fecha de expedición de la presente, "
        "de acuerdo con sus registros:\n\n"
        "| Programa académico | {carrera} |\n"
        "| Nivel educativo | Licenciatura |\n"
        "| Plan curricular | {plan} |\n\n"
        "La presente constancia se expide a solicitud del(la) interesado(a), "
        "para los fines que a su derecho convengan.",
        [],
        {"activo": False, "acepta_planes_inactivos": True, "sin_adeudos": True},
    ),
    (
        "Constancia de Estudios Parciales",
        "La {institucion}, a través de la {dependencia}, {unidad}, hace constar que:\n\n"  # noqa: E501
        "> {nombre}\n> Matrícula: {matricula}\n\n"
        "Fue estudiante de esta institución de educación superior y cursó "
        "parcialmente su plan de estudios, conforme a la siguiente información "
        "académica:\n\n"
        "| Programa académico | {carrera} |\n"
        "| Nivel educativo | Licenciatura |\n"
        "| Plan curricular | {plan} |\n"
        "| Cursó hasta | {semestre}.º semestre, de {duracion} |\n"
        "| Última inscripción | {ultima_inscripcion} |\n\n"
        "La presente constancia se expide a solicitud del(la) interesado(a), "
        "para los fines que a su derecho convengan.",
        [
            ("semestre", "Último semestre que cursó", T.SEMESTRE, "", True),
            ("ultima_inscripcion", "Ciclo de la última inscripción", T.CICLO, "", True),
        ],
        {"activo": False, "para_bajas": True},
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
        for nombre, siglas, planes in CARRERAS:
            carrera, _ = Carrera.objects.get_or_create(
                nombre=nombre, defaults={"siglas": siglas}
            )
            if not carrera.siglas:
                carrera.siglas = siglas
                carrera.save(update_fields=["siglas"])
            for clave, semestres in planes:
                PlanEstudios.objects.get_or_create(
                    carrera=carrera,
                    clave=clave,
                    defaults={"duracion_semestres": semestres},
                )
        for nombre, cuerpo, campos, *resto in TIPOS:
            extras = dict(resto[0]) if resto else {}
            firma = extras.pop("firma", None)
            tipo, creado = TipoDocumento.objects.get_or_create(
                nombre=nombre, defaults={"cuerpo": cuerpo, **extras}
            )
            if not (creado or options["actualizar"]):
                continue
            if not creado:  # si se ofrece o no, ya lo decidió el administrador
                extras.pop("activo", None)
            tipo.cuerpo = cuerpo
            if firma:
                tipo.puesto_firmante = Puesto.objects.filter(
                    cargo=firma
                ).first() or Puesto.objects.create(cargo=firma)
            for atributo, valor in extras.items():
                setattr(tipo, atributo, valor)
            tipo.save()
            tipo.campos.all().delete()
            for orden, (clave, etiqueta, tp, opciones, requerido, *resto) in enumerate(
                campos
            ):
                CampoTipo.objects.create(
                    tipo_documento=tipo,
                    clave=clave,
                    etiqueta=etiqueta,
                    tipo=tp,
                    opciones=opciones,
                    requerido=requerido,
                    valor_inicial=resto[0] if resto else "",
                    orden=orden,
                )
        if options["admin_user"] and options["admin_password"]:
            User.objects.create_superuser(
                options["admin_user"], password=options["admin_password"]
            )
        self.stdout.write(self.style.SUCCESS("Datos iniciales listos."))
