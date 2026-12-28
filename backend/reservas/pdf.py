"""Comprobante en PDF membretado para reservas de espacios y recursos."""

from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer

from constancias.pdf import escape, fecha_larga
from pagos.ficha import (
    ETIQUETA,
    SUBTITULO,
    TEXTO,
    TITULO,
    hoja_membretada,
    tabla_de_renglones,
)

from .models import Reserva


def _nombre_usuario(usuario) -> str:
    if not usuario:
        return "-"
    return usuario.get_full_name() or usuario.username


def reserva_en_pdf(reserva: Reserva) -> bytes:
    """Construye el comprobante oficial de apartado/préstamo en PDF."""
    horario = (
        f"{reserva.hora_inicio.strftime('%H:%M')} a "
        f"{reserva.hora_fin.strftime('%H:%M')}"
    )
    recurso = reserva.recurso
    filas = [
        [Paragraph("Campo", ETIQUETA), Paragraph("Detalle", ETIQUETA)],
        [
            Paragraph("Estado", ETIQUETA),
            Paragraph(escape(reserva.get_estado_display()), TEXTO),
        ],
        [
            Paragraph("Espacio / recurso", ETIQUETA),
            Paragraph(
                escape(f"{recurso.nombre} ({recurso.get_tipo_display()})"), TEXTO
            ),
        ],
        [
            Paragraph("Ubicacion", ETIQUETA),
            Paragraph(escape(recurso.ubicacion or "-"), TEXTO),
        ],
        [
            Paragraph("Fecha y horario", ETIQUETA),
            Paragraph(escape(f"{fecha_larga(reserva.fecha)} ({horario})"), TEXTO),
        ],
        [
            Paragraph("Solicitante", ETIQUETA),
            Paragraph(escape(reserva.quien), TEXTO),
        ],
        [
            Paragraph("Area", ETIQUETA),
            Paragraph(escape(reserva.area or "-"), TEXTO),
        ],
        [
            Paragraph("Motivo", ETIQUETA),
            Paragraph(escape(reserva.motivo), TEXTO),
        ],
        [
            Paragraph("Asistentes", ETIQUETA),
            Paragraph(
                str(reserva.asistentes) if reserva.asistentes is not None else "-",
                TEXTO,
            ),
        ],
    ]
    if reserva.autorizada_por:
        filas.append(
            [
                Paragraph("Autorizada por", ETIQUETA),
                Paragraph(escape(_nombre_usuario(reserva.autorizada_por)), TEXTO),
            ]
        )
    if reserva.entregada_en:
        entregado = reserva.entregada_en.strftime("%d/%m/%Y %H:%M")
        filas.append(
            [
                Paragraph("Entregado / inicio uso", ETIQUETA),
                Paragraph(
                    escape(f"{entregado} ({_nombre_usuario(reserva.entregada_por)})"),
                    TEXTO,
                ),
            ]
        )
    if reserva.devuelta_en:
        devuelto = reserva.devuelta_en.strftime("%d/%m/%Y %H:%M")
        filas.append(
            [
                Paragraph("Devolucion / cierre", ETIQUETA),
                Paragraph(
                    escape(f"{devuelto} ({_nombre_usuario(reserva.devuelta_a)})"),
                    TEXTO,
                ),
            ]
        )
    if reserva.nota_devolucion:
        filas.append(
            [
                Paragraph("Nota de devolucion", ETIQUETA),
                Paragraph(escape(reserva.nota_devolucion), TEXTO),
            ]
        )
    if reserva.motivo_rechazo:
        filas.append(
            [
                Paragraph("Motivo rechazo / cancelacion", ETIQUETA),
                Paragraph(escape(reserva.motivo_rechazo), TEXTO),
            ]
        )

    contenido = [
        Paragraph(f"Comprobante de reserva {escape(reserva.folio)}", TITULO),
        Spacer(1, 6),
        tabla_de_renglones(filas, [5.0 * cm, None]),
        Spacer(1, 10),
    ]
    if reserva.notas:
        contenido += [
            Paragraph("Notas adicionales", SUBTITULO),
            Paragraph(escape(reserva.notas), TEXTO),
            Spacer(1, 12),
        ]
    contenido += [
        Spacer(1, 20),
        tabla_de_renglones(
            [
                [
                    Paragraph("Solicitante", ETIQUETA),
                    Paragraph("Autorizo / Entrego", ETIQUETA),
                ],
                [
                    Paragraph("<br/><br/>______________________________", TEXTO),
                    Paragraph("<br/><br/>______________________________", TEXTO),
                ],
                [
                    Paragraph(escape(reserva.quien), TEXTO),
                    Paragraph(
                        escape(
                            _nombre_usuario(
                                reserva.entregada_por or reserva.autorizada_por
                            )
                        ),
                        TEXTO,
                    ),
                ],
            ],
            [None, None],
        ),
    ]
    return hoja_membretada(f"Reserva {reserva.folio}", contenido)
