"""Todo lo que el sistema tiene de un alumno, en un Excel: su derecho de acceso."""

import io

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from atencion.models import Caso
from constancias.models import Alumno, Documento
from constancias.reportes import _agregar, _encabezado
from extracurriculares.models import InscripcionAE, LiberacionAE
from horarios.models import Respuesta
from laboratorios.models import Prestamo
from mantenimiento.models import Solicitud as Falla
from pagos.models import Adeudo, Ficha, FotoTicket, Pago
from solicitudes.models import Cuenta, Solicitud

from .models import Enterado, Peticion


def _dia(momento):
    """Solo la fecha, la de aquí."""
    return momento and timezone.localdate(momento)


def _hilo(caso: Caso) -> str:
    """Lo que se escribió después: también es suyo."""
    return "\n".join(
        f"{_dia(r.creado)}, {'alumno' if r.de_alumno else 'Facultad'}: {r.mensaje}"
        for r in caso.respuestas.all()
    )


def _estado_inscripcion_ae(insc: InscripcionAE) -> str:
    horas = sum(float(a.horas_acreditadas) for a in insc.asistencias.all() if a.asistio)
    return f"{insc.get_estado_display()} ({horas:.2f} h)"


def _credenciales_alumno(alumno: Alumno):
    from badges.models import Credencial

    return (
        Credencial.objects.filter(alumno=alumno)
        .select_related("insignia")
        .defer("insignia__imagen_png", "credencial_json", "jwt_firmado")
        .order_by("emitida_en", "id")
    )


def _inscripciones_cursos(alumno: Alumno):
    from cursos.models import InscripcionCurso

    return (
        InscripcionCurso.objects.filter(alumno=alumno)
        .select_related("curso", "credencial_badge")
        .order_by("inscrita_en", "id")
    )


def _hojas(alumno: Alumno) -> dict:
    """Título de cada hoja → sus columnas y sus renglones."""
    suyo = {"alumno": alumno}
    fotos = FotoTicket.objects.filter(ficha__alumno=alumno).count()
    documentos = Documento.objects.filter(**suyo).order_by("fecha")
    fichas = Ficha.objects.filter(**suyo).order_by("creada")
    return {
        "Datos": (
            ("Dato", "Lo que hay"),
            [
                ("Matrícula", alumno.matricula),
                ("Nombre", alumno.nombre),
                ("Correo", alumno.correo),
                ("Carrera", alumno.carrera),
                ("Plan", alumno.plan),
                ("Semestre", alumno.semestre),
                ("Estatus en el padrón", alumno.estatus),
                ("Estado", alumno.get_estado_display()),
                ("Cuenta en la página", "Sí" if Cuenta.objects.filter(**suyo) else ""),
                ("Fotos de tickets guardadas", fotos),
                (
                    "Documentos con su fotografía",
                    documentos.exclude(huella_foto="").count(),
                ),
            ],
        ),
        "Documentos": (
            (
                "Fecha", "Documento", "Folio o código", "Pago", "Cancelado",
                "Lo que dice",
            ),
            [
                (
                    _dia(d.fecha), d.nombre_de_tipo, d.folio or d.codigo,
                    d.get_estado_pago_display(), "Sí" if d.cancelado else "",
                    "; ".join(f"{c}: {v}" for c, v in d.datos.items()),
                )
                for d in documentos.select_related("tipo")
            ],
        ),
        "Fichas": (
            (
                "Fecha", "Concepto", "Ficha", "Monto", "Folio o clave que dio",
                "Se le entregó",
            ),
            [
                (
                    _dia(f.creada), f.concepto, f.referencia, f.monto, f.folio_ticket,
                    f.entregada and f"{_dia(f.entregada)} {f.nota_de_entrega}".strip(),
                )
                for f in fichas.prefetch_related("renglones__concepto")
            ],
        ),
        "Pagos": (
            ("Fecha", "Concepto", "Folio o clave", "Monto", "Anulado"),
            [
                (p.fecha, p.ficha.concepto, p.clave, p.monto, _dia(p.anulado))
                for p in Pago.objects.filter(ficha__alumno=alumno)
                .select_related("ficha")
                .prefetch_related("ficha__renglones__concepto")
                .order_by("fecha")
            ],
        ),
        "Adeudos": (
            ("Cargado", "Qué", "Monto", "Quitado o condonado", "Motivo"),
            [
                (_dia(a.cargado), str(a), a.monto, _dia(a.cancelado), a.motivo)
                for a in Adeudo.objects.filter(**suyo).select_related("concepto")
            ],
        ),
        "Solicitudes": (
            ("Fecha", "Qué pidió", "Lo que escribió", "Rechazo"),
            [
                (
                    _dia(s.creada), str(s.tipo),
                    "; ".join(f"{c}: {v}" for c, v in s.campos.items()), s.rechazo,
                )
                for s in Solicitud.objects.filter(**suyo).select_related("tipo")
            ],
        ),
        "Laboratorios": (
            ("Fecha", "Material", "Taller", "Cantidad", "Estado", "Notas"),
            [
                (
                    _dia(p.fecha_prestamo),
                    p.material.nombre,
                    p.material.taller,
                    p.cantidad,
                    p.get_estado_display(),
                    "; ".join(filter(None, [p.notas, p.nota_devolucion])),
                )
                for p in Prestamo.objects.filter(**suyo)
                .select_related("material")
                .order_by("fecha_prestamo")
            ],
        ),
        "Reportes de fallas": (
            ("Fecha", "Folio", "Qué falla", "Lugar", "Estado", "Detalle"),
            [
                (
                    _dia(f.fecha),
                    f.folio,
                    f.titulo,
                    f.lugar,
                    f.get_estado_display(),
                    f.detalle,
                )
                for f in Falla.objects.filter(reportada_por_alumno=alumno).order_by(
                    "fecha"
                )
            ],
        ),
        "Atención": (
            (
                "Fecha",
                "Folio",
                "Tipo",
                "Categoría",
                "Asunto",
                "Estado",
                "Mensaje",
                "Seguimiento",
            ),
            [
                (
                    _dia(c.creado),
                    c.folio,
                    c.get_tipo_display(),
                    c.get_categoria_display(),
                    c.asunto,
                    c.get_estado_display(),
                    c.mensaje,
                    _hilo(c),
                )
                for c in Caso.objects.filter(**suyo)
                .prefetch_related("respuestas")
                .order_by("creado")
            ],
        ),
        "Materias que llevaría": (
            ("Fecha", "Encuesta", "Materia", "Se apuntó"),
            [
                (
                    _dia(r.fecha), str(r.encuesta), str(r.materia),
                    "Sí" if r.situacion else "",
                )
                for r in Respuesta.objects.filter(**suyo)
                .select_related("encuesta", "materia", "adeudo__concepto")
                .order_by("fecha")
            ],
        ),
        "Extracurriculares": (
            (
                "Tipo",
                "Fecha",
                "Actividad o folio",
                "Área o nivel",
                "Periodo",
                "Estado o horas",
                "Detalle o aviso",
            ),
            [
                *(
                    (
                        "Inscripción",
                        _dia(i.inscrita_en),
                        i.actividad.nombre,
                        i.actividad.area.nombre,
                        i.actividad.periodo,
                        _estado_inscripcion_ae(i),
                        i.aviso_emitido,
                    )
                    for i in InscripcionAE.objects.filter(**suyo)
                    .select_related("actividad", "actividad__area")
                    .prefetch_related("asistencias")
                    .order_by("inscrita_en")
                ),
                *(
                    (
                        "Liberación",
                        _dia(lib.liberada_en),
                        lib.folio,
                        lib.clave,
                        lib.periodo,
                        f"{float(lib.horas_acumuladas):.2f} h válidas",
                        lib.observaciones,
                    )
                    for lib in LiberacionAE.objects.filter(**suyo).order_by("nivel")
                ),
            ],
        ),
        "Insignias": (
            (
                "Folio",
                "Código",
                "Insignia",
                "Tipo",
                "Estado",
                "Emitida",
                "Vigencia",
                "Revocada",
                "Motivo",
            ),
            [
                (
                    c.folio,
                    c.codigo_formateado,
                    c.insignia.nombre,
                    c.insignia.get_tipo_display(),
                    c.estado.capitalize(),
                    _dia(c.emitida_en),
                    _dia(c.vence_en) if c.vence_en else "Permanente",
                    _dia(c.revocada_en) if c.revocada_en else "",
                    c.motivo_revocacion,
                )
                for c in _credenciales_alumno(alumno)
            ],
        ),
        "Cursos": (
            (
                "Folio",
                "Código",
                "Curso o diplomado",
                "Tipo",
                "Modalidad",
                "Estado",
                "Inscrito",
                "Completado",
                "Calificación final",
                "Insignia OBv3",
            ),
            [
                (
                    ins.folio,
                    ins.codigo_formateado,
                    ins.curso.titulo,
                    ins.curso.get_tipo_display(),
                    ins.curso.get_modalidad_display(),
                    ins.get_estado_display(),
                    _dia(ins.inscrita_en),
                    _dia(ins.completada_en) if ins.completada_en else "",
                    float(ins.calificacion_final)
                    if ins.calificacion_final is not None
                    else "",
                    ins.credencial_badge.codigo_formateado
                    if ins.credencial_badge_id
                    else "",
                )
                for ins in _inscripciones_cursos(alumno)
            ],
        ),
        "Privacidad": (
            ("Fecha", "Qué", "Detalle", "Respuesta"),
            [
                *(
                    (_dia(e.fecha), "Leyó el aviso de privacidad", str(e.aviso), "")
                    for e in Enterado.objects.filter(**suyo).select_related("aviso")
                ),
                *(
                    (
                        _dia(p.creada), f"{p.folio}: {p.get_derecho_display()}",
                        p.detalle, p.respuesta,
                    )
                    for p in Peticion.objects.filter(**suyo)
                ),
            ],
        ),
    }  # fmt: skip


def en_excel(alumno: Alumno) -> HttpResponse:
    """Una hoja por cada cosa; las fotos se cuentan y se piden aparte."""
    libro = Workbook()
    libro.remove(libro.active)
    for titulo, (columnas, filas) in _hojas(alumno).items():
        hoja = libro.create_sheet(titulo)
        _encabezado(hoja, 1, columnas)
        for fila in filas:
            _agregar(hoja, fila)
        for numero in range(1, len(columnas) + 1):
            hoja.column_dimensions[get_column_letter(numero)].width = 28
        hoja.freeze_panes = "A2"
    salida = io.BytesIO()
    libro.save(salida)
    respuesta = HttpResponse(
        salida.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    nombre = f"datos_{alumno.matricula}_{timezone.localdate()}.xlsx"
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta
