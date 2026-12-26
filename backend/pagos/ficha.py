"""La ficha de pago en PDF."""

import io
import re

from django.conf import settings
from django.utils import timezone
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from constancias.models import formatear_codigo
from constancias.pdf import (
    AZUL,
    GRIS,
    LINEA,
    MARGEN_X,
    ORO,
    TINTA,
    escape,
    fecha_larga,
    imagen_qr,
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


def _aviso(ficha: Ficha, pagina: str) -> Table:
    """El QR para avisar que ya se pagó, y cómo hacerlo sin él."""
    qr = io.BytesIO()
    imagen_qr(f"{pagina}/{ficha.codigo}").save(qr, "PNG")
    texto = [
        Paragraph("Cuando ya hayas pagado, avísanos", SUBTITULO),
        Paragraph(
            "Escanea este código y dinos si fue por SPEI o sube la foto de tu ticket. "
            f"También puedes entrar a <b>{escape(pagina.split('://')[-1])}</b> y "
            f"escribir <b>{formatear_codigo(ficha.codigo)}</b>. Ahí mismo ves si tu "
            "pago ya quedó.",
            TEXTO,
        ),
    ]
    tabla = Table([[Image(qr, 3 * cm, 3 * cm), texto]], colWidths=[3.6 * cm, None])
    tabla.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return tabla


def generar_ficha(ficha: Ficha, pagina: str) -> bytes:
    """El PDF con los datos, cómo pagar y la ``pagina`` donde se avisa."""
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
            "Atrás del ticket que te da el banco escribe tu nombre y tu matrícula, o "
            "fírmalo por enfrente. Guárdalo: te lo podemos pedir.",
            TEXTO,
        ),
        Paragraph("Si pagas por transferencia (SPEI)", SUBTITULO),
        Paragraph(
            "Transfiere el monto exacto a la CLABE y escribe los 15 dígitos de la "
            "referencia en <b>Concepto de pago</b>.",
            TEXTO,
        ),
        Spacer(1, 10),
        _aviso(ficha, pagina),
        Spacer(1, 6),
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
