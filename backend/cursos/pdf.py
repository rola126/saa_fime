"""Constancia / diploma PDF membretado con QR de verificación."""

import io

import qrcode
from django.utils import timezone
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Image as ImagenPdf
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

from constancias.pdf import escape, fecha_larga
from pagos.ficha import (
    ETIQUETA,
    SUBTITULO,
    TEXTO,
    TITULO,
    hoja_membretada,
    tabla_de_renglones,
)


def _seguro_pdf(texto: str) -> str:
    """Reemplaza caracteres fuera de cp1252 para evitar glifos rotos en Helvetica."""
    return (texto or "").encode("cp1252", errors="replace").decode("cp1252")


def _qr_flowable(url: str, lado_cm: float = 3.0) -> ImagenPdf:
    qr = qrcode.QRCode(border=1, box_size=6)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1d3a5f", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImagenPdf(buf, width=lado_cm * cm, height=lado_cm * cm)


def constancia_curso_pdf(inscripcion, url_verificacion: str) -> bytes:
    """Genera el PDF membretado de constancia/diploma de un curso completado."""
    curso = inscripcion.curso
    estilo_centro = ParagraphStyle(
        "curso_centro",
        parent=TITULO,
        alignment=TA_CENTER,
        fontSize=16,
        leading=20,
    )
    estilo_nombre = ParagraphStyle(
        "curso_nombre",
        parent=TITULO,
        alignment=TA_CENTER,
        fontSize=14,
        leading=18,
        textColor=HexColor("#1d3a5f"),
    )
    estilo_texto_centro = ParagraphStyle(
        "curso_texto_centro",
        parent=TEXTO,
        alignment=TA_CENTER,
        fontSize=10,
        leading=14,
    )

    fecha_cierre = (
        fecha_larga(timezone.localtime(inscripcion.completada_en))
        if inscripcion.completada_en
        else fecha_larga(timezone.localtime(timezone.now()))
    )
    tipo_txt = _seguro_pdf(curso.get_tipo_display())
    titulo_txt = _seguro_pdf(curso.titulo)
    participante = _seguro_pdf(inscripcion.participante_nombre)

    contenido: list = [
        Paragraph(f"Constancia de {tipo_txt}", estilo_centro),
        Spacer(1, 8),
        Paragraph("Se otorga la presente constancia a:", estilo_texto_centro),
        Spacer(1, 4),
        Paragraph(escape(participante), estilo_nombre),
        Spacer(1, 8),
        Paragraph(
            f"Por haber acreditado satisfactoriamente el {escape(tipo_txt.lower())} "
            f"<b>{escape(titulo_txt)}</b>.",
            estilo_texto_centro,
        ),
        Spacer(1, 12),
    ]

    filas = [
        ("Folio", _seguro_pdf(inscripcion.folio)),
        ("Código de verificación", _seguro_pdf(inscripcion.codigo_formateado)),
        ("Tipo", tipo_txt),
        ("Modalidad", _seguro_pdf(curso.get_modalidad_display())),
        ("Duración", f"{curso.duracion_horas} horas"),
        ("Fecha de acreditación", _seguro_pdf(fecha_cierre)),
    ]
    if curso.instructor_nombre:
        filas.append(("Instructor / responsable", _seguro_pdf(curso.instructor_nombre)))
    if inscripcion.calificacion_final is not None:
        filas.append(
            ("Calificación final", f"{inscripcion.calificacion_final:.2f} / 100")
        )
    if inscripcion.credencial_badge_id:
        filas.append(
            (
                "Insignia Open Badges 3.0",
                _seguro_pdf(inscripcion.credencial_badge.codigo_formateado),
            )
        )

    contenido.append(Paragraph("Detalles del programa", SUBTITULO))
    contenido.append(
        tabla_de_renglones(
            [(k, v) for k, v in filas],
            [6.0 * cm, None],
        )
    )
    contenido.append(Spacer(1, 14))

    bloque_qr = Table(
        [
            [
                _qr_flowable(url_verificacion),
                [
                    Paragraph("Verificación pública", SUBTITULO),
                    Paragraph(
                        "Escanea este código QR o consulta la siguiente dirección "
                        "para validar la autenticidad de esta constancia:",
                        ETIQUETA,
                    ),
                    Spacer(1, 4),
                    Paragraph(escape(_seguro_pdf(url_verificacion)), TEXTO),
                ],
            ]
        ],
        colWidths=[3.6 * cm, None],
    )
    bloque_qr.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    contenido.append(bloque_qr)
    return hoja_membretada(f"Constancia {inscripcion.folio}", contenido)
