"""Generación de PDFs membretados para oficios y minutas."""

from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer

from constancias.pdf import escape, fecha_larga
from pagos.ficha import (
    DATO,
    ETIQUETA,
    SUBTITULO,
    TEXTO,
    TITULO,
    hoja_membretada,
    tabla_de_renglones,
)

from .models import Minuta, Oficio


def _parrafos(texto: str) -> list:
    bloques = []
    for linea in (texto or "").splitlines():
        limpia = linea.strip()
        if limpia:
            bloques.append(Paragraph(escape(limpia), TEXTO))
            bloques.append(Spacer(1, 5))
    return bloques


def oficio_en_pdf(oficio: Oficio) -> bytes:
    """Construye el PDF oficial membretado de un oficio."""
    contenido = [
        Paragraph(f"Oficio No. {escape(oficio.folio)}", TITULO),
        Paragraph(escape(fecha_larga(oficio.fecha)), ETIQUETA),
    ]
    if oficio.estado == Oficio.Estado.CANCELADO:
        contenido.append(
            Paragraph(
                f"<b>CANCELADO</b> - {escape(oficio.motivo_cancelacion)}",
                DATO,
            )
        )
    contenido += [
        Spacer(1, 8),
        Paragraph(f"<b>Asunto:</b> {escape(oficio.asunto)}", TEXTO),
        Spacer(1, 12),
        Paragraph(escape(oficio.destinatario), DATO),
    ]
    if oficio.cargo_destinatario:
        contenido.append(Paragraph(escape(oficio.cargo_destinatario), TEXTO))
    if oficio.dependencia:
        contenido.append(Paragraph(escape(oficio.dependencia), TEXTO))
    contenido += [
        Paragraph("PRESENTE.", DATO),
        Spacer(1, 10),
        *_parrafos(oficio.cuerpo or "(Sin texto registrado)"),
        Spacer(1, 24),
        Paragraph("ATENTAMENTE", DATO),
        Spacer(1, 26),
        Paragraph("________________________________________", TEXTO),
    ]
    if oficio.firmante_nombre:
        contenido.append(Paragraph(escape(oficio.firmante_nombre), DATO))
    if oficio.firmante_cargo:
        contenido.append(Paragraph(escape(oficio.firmante_cargo), TEXTO))
    if oficio.con_copia:
        contenido += [
            Spacer(1, 14),
            Paragraph(f"c.c.p. {escape(oficio.con_copia)}", ETIQUETA),
        ]
    return hoja_membretada(f"Oficio {oficio.folio}", contenido)


def minuta_en_pdf(minuta: Minuta) -> bytes:
    """Construye el PDF oficial membretado de una minuta con sus acuerdos."""
    horario = ""
    if minuta.hora_inicio:
        horario = minuta.hora_inicio.strftime("%H:%M")
        if minuta.hora_fin:
            horario += f" a {minuta.hora_fin.strftime('%H:%M')}"

    contenido = [
        Paragraph(f"Minuta {escape(minuta.folio)}", TITULO),
        Paragraph(escape(minuta.titulo), SUBTITULO),
        Spacer(1, 8),
        tabla_de_renglones(
            [
                [Paragraph("Dato", ETIQUETA), Paragraph("Detalle", ETIQUETA)],
                [
                    Paragraph("Tipo / Estado", ETIQUETA),
                    Paragraph(
                        escape(
                            f"{minuta.get_tipo_display()} / "
                            f"{minuta.get_estado_display()}"
                        ),
                        TEXTO,
                    ),
                ],
                [
                    Paragraph("Fecha y horario", ETIQUETA),
                    Paragraph(
                        escape(
                            f"{fecha_larga(minuta.fecha)}"
                            f"{f' ({horario})' if horario else ''}"
                        ),
                        TEXTO,
                    ),
                ],
                [
                    Paragraph("Lugar", ETIQUETA),
                    Paragraph(escape(minuta.lugar or "-"), TEXTO),
                ],
                [
                    Paragraph("Convoco", ETIQUETA),
                    Paragraph(escape(minuta.convoco or "-"), TEXTO),
                ],
            ],
            [4.5 * cm, None],
        ),
        Spacer(1, 10),
    ]

    if minuta.asistentes:
        contenido.append(Paragraph("Asistentes", SUBTITULO))
        contenido += _parrafos(minuta.asistentes)

    if minuta.orden_del_dia:
        contenido.append(Paragraph("Orden del dia", SUBTITULO))
        contenido += _parrafos(minuta.orden_del_dia)

    if minuta.resumen:
        contenido.append(Paragraph("Desarrollo y puntos tratados", SUBTITULO))
        contenido += _parrafos(minuta.resumen)

    acuerdos = list(minuta.acuerdos.all().order_by("fecha_limite", "id"))
    contenido.append(Paragraph("Acuerdos", SUBTITULO))
    if acuerdos:
        filas = [
            [
                Paragraph("Acuerdo", ETIQUETA),
                Paragraph("Responsable", ETIQUETA),
                Paragraph("Limite", ETIQUETA),
                Paragraph("Estado", ETIQUETA),
            ]
        ]
        for ac in acuerdos:
            limite = ac.fecha_limite.strftime("%d/%m/%Y") if ac.fecha_limite else "-"
            resp = ac.responsable_nombre or (
                ac.responsable.get_full_name() or ac.responsable.username
                if ac.responsable
                else "-"
            )
            filas.append(
                [
                    Paragraph(escape(ac.descripcion), TEXTO),
                    Paragraph(escape(resp), TEXTO),
                    Paragraph(limite, TEXTO),
                    Paragraph(escape(ac.get_estado_display()), TEXTO),
                ]
            )
        contenido.append(
            tabla_de_renglones(filas, [None, 3.8 * cm, 2.5 * cm, 2.6 * cm])
        )
    else:
        contenido.append(Paragraph("Sin acuerdos registrados.", TEXTO))

    contenido += [
        Spacer(1, 22),
        Paragraph("Firmas de conformidad", SUBTITULO),
    ]
    asistentes_lineas = [
        ln.strip() for ln in (minuta.asistentes or "").splitlines() if ln.strip()
    ]
    if asistentes_lineas:
        for nombre in asistentes_lineas[:12]:
            contenido.append(Spacer(1, 14))
            contenido.append(
                Paragraph(
                    f"______________________________  {escape(nombre)}",
                    TEXTO,
                )
            )
    else:
        contenido.append(Spacer(1, 18))
        contenido.append(Paragraph("______________________________", TEXTO))

    return hoja_membretada(f"Minuta {minuta.folio}", contenido)
