"""Certificado PDF membretado para una insignia Open Badges 3.0."""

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

from .imagen import imagen_base_insignia


def _seguro_pdf(texto: str) -> str:
    """Sustituye caracteres fuera de cp1252 para evitar cuadros negros en Helvetica."""
    return (texto or "").encode("cp1252", errors="replace").decode("cp1252")


def _qr_flowable(url: str, lado_cm: float = 3.2) -> ImagenPdf:
    qr = qrcode.QRCode(border=1, box_size=6)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1d3a5f", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImagenPdf(buf, width=lado_cm * cm, height=lado_cm * cm)


def credencial_en_pdf(credencial, url_verificacion: str) -> bytes:
    """Genera el certificado PDF de una credencial digital con emblema y QR."""
    insignia = credencial.insignia
    emblema_buf = io.BytesIO(imagen_base_insignia(insignia))
    emblema = ImagenPdf(emblema_buf, width=4.2 * cm, height=4.2 * cm)

    estado_mapa = {
        "vigente": "VIGENTE",
        "vencida": "VENCIDA",
        "revocada": "REVOCADA",
    }
    estado = credencial.estado
    estado_txt = estado_mapa.get(estado, estado.upper())

    emitida = fecha_larga(timezone.localtime(credencial.emitida_en))
    vence = (
        fecha_larga(timezone.localtime(credencial.vence_en))
        if credencial.vence_en
        else "Permanente (sin vencimiento)"
    )

    estilo_centro = ParagraphStyle(
        "badge_centro",
        parent=TITULO,
        alignment=TA_CENTER,
        fontSize=15,
        leading=19,
    )
    estilo_receptor = ParagraphStyle(
        "badge_receptor",
        parent=TITULO,
        alignment=TA_CENTER,
        fontSize=13,
        leading=17,
        textColor=HexColor("#1d3a5f"),
    )
    estilo_alerta = ParagraphStyle(
        "badge_alerta",
        parent=TEXTO,
        alignment=TA_CENTER,
        textColor=HexColor("#9e1c1c"),
    )

    contenido: list = [
        Paragraph("Insignia Digital Verificable (Open Badges 3.0)", estilo_centro),
        Spacer(1, 6),
    ]

    if estado == "revocada":
        motivo = _seguro_pdf(credencial.motivo_revocacion)
        contenido.append(
            Paragraph(
                f"<b>ATENCIÓN: CREDENCIAL REVOCADA.</b> Motivo: {escape(motivo)}",
                estilo_alerta,
            )
        )
        contenido.append(Spacer(1, 6))
    elif estado == "vencida":
        contenido.append(
            Paragraph(
                "<b>ATENCIÓN: CREDENCIAL VENCIDA.</b>",
                estilo_alerta,
            )
        )
        contenido.append(Spacer(1, 6))

    encabezado = Table(
        [
            [
                emblema,
                [
                    Paragraph(escape(_seguro_pdf(insignia.nombre)), TITULO),
                    Paragraph(
                        escape(_seguro_pdf(insignia.get_tipo_display())),
                        ETIQUETA,
                    ),
                    Spacer(1, 8),
                    Paragraph("Otorgada a:", ETIQUETA),
                    Paragraph(
                        escape(_seguro_pdf(credencial.receptor_nombre)),
                        estilo_receptor,
                    ),
                ],
            ]
        ],
        colWidths=[4.8 * cm, None],
    )
    encabezado.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    contenido += [encabezado, Spacer(1, 10)]

    filas = [
        [Paragraph("Dato", ETIQUETA), Paragraph("Detalle", ETIQUETA)],
        [Paragraph("Folio", TEXTO), Paragraph(escape(credencial.folio), TEXTO)],
        [
            Paragraph("Código de verificación", TEXTO),
            Paragraph(escape(credencial.codigo_formateado), TEXTO),
        ],
        [Paragraph("Estado", TEXTO), Paragraph(escape(estado_txt), TEXTO)],
        [Paragraph("Fecha de emisión", TEXTO), Paragraph(escape(emitida), TEXTO)],
        [Paragraph("Vigencia", TEXTO), Paragraph(escape(vence), TEXTO)],
    ]
    if insignia.lista_etiquetas:
        etiquetas = ", ".join(insignia.lista_etiquetas)
        filas.append(
            [
                Paragraph("Habilidades", TEXTO),
                Paragraph(escape(_seguro_pdf(etiquetas)), TEXTO),
            ]
        )
    contenido += [tabla_de_renglones(filas, [5.0 * cm, None]), Spacer(1, 10)]

    contenido.append(Paragraph("Descripción", SUBTITULO))
    contenido.append(Paragraph(escape(_seguro_pdf(insignia.descripcion)), TEXTO))
    contenido.append(Spacer(1, 6))

    contenido.append(Paragraph("Criterios de obtención", SUBTITULO))
    contenido.append(Paragraph(escape(_seguro_pdf(insignia.criterios)), TEXTO))
    contenido.append(Spacer(1, 6))

    if credencial.evidencia_url or credencial.evidencia_nota:
        contenido.append(Paragraph("Evidencia", SUBTITULO))
        if credencial.evidencia_nota:
            contenido.append(
                Paragraph(escape(_seguro_pdf(credencial.evidencia_nota)), TEXTO)
            )
        if credencial.evidencia_url:
            contenido.append(
                Paragraph(escape(_seguro_pdf(credencial.evidencia_url)), ETIQUETA)
            )
        contenido.append(Spacer(1, 6))

    qr_bloque = Table(
        [
            [
                _qr_flowable(url_verificacion),
                [
                    Paragraph("Verificación criptográfica en línea", SUBTITULO),
                    Paragraph(
                        "Escanea el código QR o visita la siguiente dirección para "
                        "comprobar la firma digital Ed25519 (did:web) y el estado de "
                        "revocación conforme a Open Badges 3.0:",
                        TEXTO,
                    ),
                    Spacer(1, 4),
                    Paragraph(escape(_seguro_pdf(url_verificacion)), ETIQUETA),
                ],
            ]
        ],
        colWidths=[3.8 * cm, None],
    )
    qr_bloque.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.75, HexColor("#d9b44f")),
                ("BACKGROUND", (0, 0), (-1, -1), HexColor("#f5f7fb")),
                ("PADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    contenido.append(qr_bloque)

    return hoja_membretada(f"Insignia {credencial.folio}", contenido)
