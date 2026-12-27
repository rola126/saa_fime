"""Hojas PDF de Mantenimiento: QR para reportar fallas y checklist TPM."""

from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

from constancias.pdf import escape
from pagos.ficha import (
    DATO,
    ETIQUETA,
    SUBTITULO,
    TEXTO,
    TITULO,
    hoja_membretada,
    qr_de,
    tabla_de_renglones,
)

from .models import Equipo, Rutina


def generar_qr_equipo(equipo: Equipo, url_portal: str) -> bytes:
    """Cartel imprimible con QR para que el alumno reporte una falla del equipo."""
    enlace = f"{url_portal}?reportar_equipo={equipo.pk}"
    qr = qr_de(enlace, 8 * cm)
    datos = [
        [Paragraph("Equipo", ETIQUETA), Paragraph(escape(equipo.nombre), DATO)],
        [
            Paragraph("Taller o laboratorio", ETIQUETA),
            Paragraph(escape(equipo.lugar), DATO),
        ],
    ]
    if equipo.numero:
        datos.append(
            [Paragraph("Inventario", ETIQUETA), Paragraph(escape(equipo.numero), DATO)]
        )
    ficha = Table(datos, colWidths=[5 * cm, None])
    ficha.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    caja_qr = Table([[qr]], colWidths=[16 * cm])
    caja_qr.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    return hoja_membretada(
        f"Reportar falla - {equipo.nombre}",
        [
            Paragraph("¿Este equipo tiene una falla?", TITULO),
            Spacer(1, 8),
            Paragraph(
                "Escanea este código QR con tu celular, entra a tu página de alumno "
                "y cuéntanos qué falla (puedes agregar una foto). Ahí mismo verás "
                "cuando quede resuelta.",
                TEXTO,
            ),
            Spacer(1, 14),
            ficha,
            Spacer(1, 20),
            caja_qr,
            Spacer(1, 12),
            Paragraph(
                f"También puedes entrar a: <b>{escape(enlace)}</b>",
                ETIQUETA,
            ),
        ],
    )


def generar_hoja_rutina(rutina: Rutina) -> bytes:
    """Hoja imprimible para pegar en el taller con los puntos de revisión TPM."""
    encargado = (
        rutina.quien.get_full_name() or rutina.quien.get_username()
        if rutina.quien
        else "Mantenimiento e intendencia"
    )
    info = [
        [Paragraph("Lugar", ETIQUETA), Paragraph(escape(rutina.lugar), DATO)],
        [
            Paragraph("Frecuencia", ETIQUETA),
            Paragraph(escape(rutina.get_cada_display()), DATO),
        ],
        [Paragraph("Encargado", ETIQUETA), Paragraph(escape(encargado), DATO)],
    ]
    if rutina.equipo:
        info.append(
            [
                Paragraph("Equipo", ETIQUETA),
                Paragraph(escape(rutina.equipo.nombre), DATO),
            ]
        )
    ficha = Table(info, colWidths=[3.8 * cm, None])
    ficha.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    filas = [
        [
            Paragraph("Punto a revisar", ETIQUETA),
            Paragraph("Bien", ETIQUETA),
            Paragraph("Falla", ETIQUETA),
            Paragraph("Observaciones", ETIQUETA),
        ]
    ]
    for punto in rutina.puntos.splitlines():
        if limpio := punto.strip():
            filas.append(
                [
                    Paragraph(escape(limpio), TEXTO),
                    Paragraph("[   ]", TEXTO),
                    Paragraph("[   ]", TEXTO),
                    Paragraph("", TEXTO),
                ]
            )
    tabla = tabla_de_renglones(filas, [None, 1.8 * cm, 1.8 * cm, 5.5 * cm])
    return hoja_membretada(
        f"Rutina TPM - {rutina.titulo}",
        [
            Paragraph(escape(rutina.titulo), TITULO),
            Paragraph("Hoja de revisión y limpieza preventiva (TPM)", SUBTITULO),
            Spacer(1, 10),
            ficha,
            Spacer(1, 14),
            tabla,
            Spacer(1, 24),
            Paragraph(
                "Fecha: ____ / ____ / ________    "
                "Firma / nombre: ____________________________________",
                TEXTO,
            ),
            Spacer(1, 8),
            Paragraph(
                "Al terminar, regístrala en el sistema (Mantenimiento → Rutinas). "
                "Lo que salga con falla queda reportado de inmediato.",
                ETIQUETA,
            ),
        ],
    )
