"""La ficha de pago en PDF."""

import io
import re

from django.conf import settings
from django.utils import timezone
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from constancias.pdf import (
    AZUL,
    GRIS,
    LINEA,
    MARGEN_X,
    ORO,
    TINTA,
    escape,
    fecha_larga,
    membrete,
    pie,
)

from .models import Ficha

TEXTO = ParagraphStyle(
    "texto", fontName="Helvetica", fontSize=10.5, leading=15, textColor=TINTA
)
ETIQUETA = ParagraphStyle("etiqueta", TEXTO, textColor=GRIS)
DATO = ParagraphStyle("dato", TEXTO, fontName="Helvetica-Bold")
GRANDE = ParagraphStyle("grande", DATO, fontSize=17, leading=22)
TITULO = ParagraphStyle(
    "titulo", TEXTO, fontName="Times-Bold", fontSize=20, leading=28, textColor=AZUL
)
SUBTITULO = ParagraphStyle(
    "subtitulo", DATO, fontSize=12, leading=18, spaceBefore=12, textColor=AZUL
)


def clabe_valida(clabe: str) -> bool:
    """18 dígitos y el último, de control, correcto."""
    if not re.fullmatch(r"[0-9]{18}", clabe):
        return False
    suma = sum(
        int(digito) * peso % 10
        for digito, peso in zip(clabe[:17], (3, 7, 1) * 6, strict=False)
    )
    return -suma % 10 == int(clabe[17])


def cuenta_configurada() -> bool:
    """Están todos los datos de la cuenta y la CLABE está bien escrita."""
    return all(settings.CUENTA.values()) and clabe_valida(settings.CUENTA["clabe"])


def generar_ficha(ficha: Ficha) -> bytes:
    """El PDF con los datos y las instrucciones para pagar."""
    vence = timezone.localtime(ficha.vence)
    filas = [
        ("Concepto", ficha.concepto.nombre, DATO),
        ("Alumno", f"{ficha.alumno.nombre} ({ficha.alumno.matricula})", DATO),
        ("Monto exacto", f"${ficha.monto:,.2f} MXN", GRANDE),
        ("Referencia", ficha.referencia, GRANDE),
        ("Paga antes del", f"{fecha_larga(vence)}, {vence:%H:%M} h", DATO),
        ("Banco", "Banorte", DATO),
        ("Beneficiario", settings.CUENTA["beneficiario"], DATO),
        ("CLABE", settings.CUENTA["clabe"], DATO),
        ("Cuenta", settings.CUENTA["numero"], DATO),
    ]
    tabla = Table(
        [
            [Paragraph(etiqueta, ETIQUETA), Paragraph(escape(dato), estilo)]
            for etiqueta, dato, estilo in filas
        ],
        colWidths=[3.6 * cm, None],
    )
    tabla.setStyle(
        TableStyle(
            [
                ("LINEABOVE", (0, 0), (-1, 0), 2, ORO),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINEA),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    contenido = [
        Paragraph("Ficha de pago", TITULO),
        Spacer(1, 6),
        tabla,
        Paragraph("Si pagas en ventanilla de Banorte", SUBTITULO),
        Paragraph(
            "Deposita el monto exacto a la cuenta y pide que capturen la referencia. "
            "Guarda el recibo que te da el banco y tráelo a la Facultad.",
            TEXTO,
        ),
        Paragraph("Si pagas por transferencia (SPEI)", SUBTITULO),
        Paragraph(
            "Transfiere el monto exacto a la CLABE y escribe los 15 dígitos de la "
            "referencia en <b>Concepto de pago</b>. Luego avisa en la Facultad que ya "
            "lo hiciste: no hace falta traer recibo.",
            TEXTO,
        ),
        Spacer(1, 14),
        Paragraph(
            "Esta ficha no comprueba el pago: la Facultad lo confirma con su estado de "
            "cuenta.",
            ETIQUETA,
        ),
    ]

    def hoja(c, _):
        membrete(c)
        pie(c)

    salida = io.BytesIO()
    SimpleDocTemplate(
        salida,
        pagesize=letter,
        leftMargin=MARGEN_X,
        rightMargin=MARGEN_X,
        topMargin=3.6 * cm,
        bottomMargin=3 * cm,
        title=f"Ficha de pago {ficha.referencia}",
    ).build(contenido, onFirstPage=hoja)
    return salida.getvalue()
