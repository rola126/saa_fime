"""La orden de compra en PDF, para mandársela al proveedor."""

from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

from constancias.pdf import LINEA, ORO, escape, fecha_larga
from pagos.ficha import DATO, ETIQUETA, SUBTITULO, TEXTO, TITULO, hoja_membretada

from .models import Orden

DERECHA = ParagraphStyle("derecha", TEXTO, alignment=2)
ETIQUETA_DERECHA = ParagraphStyle("etiqueta_derecha", ETIQUETA, alignment=2)
TOTAL = ParagraphStyle("total", DATO, alignment=2, fontSize=13, leading=17)


def _cantidad(cantidad) -> str:
    """``3`` o ``2.5``, sin ceros de más."""
    return f"{cantidad:,.2f}".rstrip("0").rstrip(".")


def _descripcion(renglon) -> str:
    """Qué es y sus números de parte: el del proveedor primero, que es quien surte."""
    lineas = [
        f"<b>{escape(renglon.nombre)}</b>",
        renglon.numero_proveedor and f"Su n.º: {escape(renglon.numero_proveedor)}",
        renglon.numero and f"Nuestro n.º: {escape(renglon.numero)}",
    ]
    return "<br/>".join(filter(None, lineas))


def generar_orden(orden: Orden) -> bytes:
    """El PDF de una orden autorizada."""
    proveedor = orden.proveedor
    datos = [
        proveedor.nombre,
        proveedor.rfc and f"RFC {proveedor.rfc}",
        proveedor.telefono and f"Tel. {proveedor.telefono}",
        proveedor.correo,
    ]
    filas = [
        [
            Paragraph("Cantidad", ETIQUETA),
            Paragraph("Descripción", ETIQUETA),
            Paragraph("Costo unitario", ETIQUETA_DERECHA),
            Paragraph("Importe", ETIQUETA_DERECHA),
        ]
    ]
    filas += [
        [
            Paragraph(escape(f"{_cantidad(r.cantidad)} {r.unidad}"), TEXTO),
            Paragraph(_descripcion(r), TEXTO),
            Paragraph(f"${r.costo:,.2f}", DERECHA),
            Paragraph(f"${r.importe:,.2f}", DERECHA),
        ]
        for r in orden.renglones.all()
    ]
    renglones = Table(filas, colWidths=[3 * cm, None, 3 * cm, 3.4 * cm], repeatRows=1)
    renglones.setStyle(
        TableStyle(
            [
                ("LINEABOVE", (0, 0), (-1, 0), 2, ORO),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINEA),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    sumas = Table(
        [
            [
                Paragraph("Subtotal", DERECHA),
                Paragraph(f"${orden.subtotal:,.2f}", DERECHA),
            ],
            [
                Paragraph(f"IVA {orden.iva} %" if orden.iva else "Sin IVA", DERECHA),
                Paragraph(f"${orden.monto_iva:,.2f}", DERECHA),
            ],
            [Paragraph("Total", TOTAL), Paragraph(f"${orden.total:,.2f} MXN", TOTAL)],
        ],
        colWidths=[None, 5 * cm],
    )
    autorizo = orden.autorizada_por
    quien = autorizo.get_full_name() or autorizo.get_username()
    return hoja_membretada(
        f"Orden de compra {orden.folio}",
        [
            Paragraph(f"Orden de compra {orden.folio}", TITULO),
            Paragraph(fecha_larga(orden.autorizada), ETIQUETA),
            Paragraph("Proveedor", SUBTITULO),
            *(Paragraph(escape(d), TEXTO) for d in datos if d),
            Spacer(1, 12),
            renglones,
            Spacer(1, 6),
            sumas,
            *(
                [Paragraph("Notas", SUBTITULO), Paragraph(escape(orden.notas), TEXTO)]
                if orden.notas
                else []
            ),
            Spacer(1, 18),
            Paragraph(f"Autorizó: <b>{escape(quien)}</b>", TEXTO),
        ],
    )
