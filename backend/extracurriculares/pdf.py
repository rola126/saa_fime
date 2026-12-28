"""Constancia de liberación AE1..AE6 en PDF."""

from django.utils import timezone
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer

from constancias.pdf import escape
from pagos.ficha import (
    DERECHA,
    ETIQUETA,
    ETIQUETA_DERECHA,
    SUBTITULO,
    TEXTO,
    TITULO,
    hoja_membretada,
    tabla_de_renglones,
)

from .models import LiberacionAE


def constancia_liberacion_pdf(liberacion: LiberacionAE) -> bytes:
    """Genera la constancia membretada de liberación de una materia AE."""
    alumno = liberacion.alumno
    fecha_lib = timezone.localdate(liberacion.liberada_en).strftime("%d/%m/%Y")
    quien = liberacion.liberada_por.get_username() if liberacion.liberada_por else ""

    contenido = [
        Paragraph(f"Constancia de Liberacion {escape(liberacion.clave)}", TITULO),
        Paragraph(
            f"Folio: <b>{escape(liberacion.folio)}</b> &nbsp;|&nbsp; "
            f"Periodo: <b>{escape(liberacion.periodo)}</b> &nbsp;|&nbsp; "
            f"Fecha: <b>{escape(fecha_lib)}</b>",
            ETIQUETA,
        ),
        Spacer(1, 10),
        Paragraph("Datos del alumno", SUBTITULO),
        tabla_de_renglones(
            [
                [
                    Paragraph("Matricula", ETIQUETA),
                    Paragraph(escape(alumno.matricula), TEXTO),
                ],
                [
                    Paragraph("Nombre", ETIQUETA),
                    Paragraph(escape(alumno.nombre), TEXTO),
                ],
                [
                    Paragraph("Carrera", ETIQUETA),
                    Paragraph(escape(alumno.carrera or "Sin registrar"), TEXTO),
                ],
                [
                    Paragraph("Plan / Semestre", ETIQUETA),
                    Paragraph(
                        escape(
                            f"{alumno.plan or '-'} / "
                            f"{alumno.semestre if alumno.semestre else '-'}"
                        ),
                        TEXTO,
                    ),
                ],
                [
                    Paragraph("Materia liberada", ETIQUETA),
                    Paragraph(
                        f"Actividad Extracurricular {liberacion.nivel} "
                        f"({escape(liberacion.clave)})",
                        TEXTO,
                    ),
                ],
                [
                    Paragraph("Horas validas acumuladas", ETIQUETA),
                    Paragraph(f"{float(liberacion.horas_acumuladas):.2f} h", TEXTO),
                ],
            ],
            [5.0 * cm, None],
        ),
        Spacer(1, 12),
        Paragraph("Desglose de horas por area al momento de la liberacion", SUBTITULO),
    ]

    filas = [
        [
            Paragraph("Area", ETIQUETA),
            Paragraph("Asistidas", ETIQUETA_DERECHA),
            Paragraph("Validas", ETIQUETA_DERECHA),
            Paragraph("Tope", ETIQUETA_DERECHA),
        ]
    ]
    for item in liberacion.desglose_areas or []:
        filas.append(
            [
                Paragraph(escape(str(item.get("nombre", ""))), TEXTO),
                Paragraph(f"{float(item.get('horas_asistidas', 0)):.2f} h", DERECHA),
                Paragraph(f"{float(item.get('horas_validas', 0)):.2f} h", DERECHA),
                Paragraph(f"{int(item.get('tope_horas', 40))} h", DERECHA),
            ]
        )
    contenido.append(tabla_de_renglones(filas, [None, 3.0 * cm, 3.0 * cm, 2.5 * cm]))
    contenido.append(Spacer(1, 10))

    if liberacion.observaciones:
        contenido.append(Paragraph("Observaciones", SUBTITULO))
        contenido.append(Paragraph(escape(liberacion.observaciones), TEXTO))
        contenido.append(Spacer(1, 8))

    contenido.append(
        Paragraph(
            "Las horas se contabilizan hasta el tope configurado por area "
            "(el excedente no se acumula). Se permiten hasta 2 liberaciones "
            "por semestre.",
            ETIQUETA,
        )
    )
    if quien:
        contenido.append(Spacer(1, 6))
        contenido.append(Paragraph(f"Liberado por: {escape(quien)}", TEXTO))

    return hoja_membretada(f"Constancia {liberacion.clave}", contenido)
