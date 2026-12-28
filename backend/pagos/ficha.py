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

from .models import CuentaDeBanco, Ficha

TEXTO = ParagraphStyle(
    "texto", fontName="Helvetica", fontSize=10.5, leading=15, textColor=TINTA
)
ETIQUETA = ParagraphStyle("etiqueta", TEXTO, textColor=GRIS)
DERECHA = ParagraphStyle("derecha", TEXTO, alignment=2)
ETIQUETA_DERECHA = ParagraphStyle("etiqueta_derecha", ETIQUETA, alignment=2)
DATO = ParagraphStyle("dato", TEXTO, fontName="Helvetica-Bold")
GRANDE = ParagraphStyle("grande", DATO, fontSize=17, leading=22)
TITULO = ParagraphStyle(
    "titulo", TEXTO, fontName="Times-Bold", fontSize=20, leading=28, textColor=AZUL
)
SUBTITULO = ParagraphStyle(
    "subtitulo", DATO, fontSize=12, leading=18, spaceBefore=12, textColor=AZUL
)


SIN_CUENTA = (
    "Faltan los datos de la cuenta de banco. El administrador los pone en Pagos, "
    "«Cuenta de banco»."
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


def cuenta_puesta() -> dict[str, str]:
    """La de la pantalla o, si nadie la ha puesto ahí, la de ``.env``."""
    return CuentaDeBanco.objects.values(*settings.CUENTA).first() or settings.CUENTA


def cuenta_de_banco() -> dict[str, str] | None:
    """Donde se paga; ``None`` si le falta un dato o la CLABE está mal escrita."""
    cuenta = cuenta_puesta()
    return cuenta if all(cuenta.values()) and clabe_valida(cuenta["clabe"]) else None


def qr_de(texto: str, lado: float) -> Image:
    """El cuadro para escanear, para ponerlo en una hoja."""
    imagen = io.BytesIO()
    imagen_qr(texto).save(imagen, "PNG")
    return Image(imagen, lado, lado)


def _aviso(ficha: Ficha, pagina: str) -> Table:
    """El QR para avisar que ya se pagó, y cómo hacerlo sin él."""
    qr = qr_de(f"{pagina}/{ficha.codigo}", 3 * cm)
    texto = [
        Paragraph("Cuando ya hayas pagado, avísanos", SUBTITULO),
        Paragraph(
            "Escanea este código y escribe la clave de rastreo de tu SPEI, o sube la "
            "foto de tu ticket. "
            f"También puedes entrar a <b>{escape(pagina.split('://')[-1])}</b> y "
            f"escribir <b>{formatear_codigo(ficha.codigo)}</b>. Ahí mismo ves si tu "
            "pago ya quedó y descargas tu documento cuando esté listo. Si prefieres, "
            "avisa en la ventanilla de tu secretaria o en la Facultad.",
            TEXTO,
        ),
    ]
    tabla = Table([[qr, texto]], colWidths=[3.6 * cm, None])
    tabla.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return tabla


def hoja_membretada(titulo: str, contenido: list) -> bytes:
    """El PDF con el membrete y el pie de la Universidad."""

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
        title=titulo,
    ).build(contenido, onFirstPage=hoja, onLaterPages=hoja)
    return salida.getvalue()


def tabla_de_renglones(filas: list, anchos: list) -> Table:
    """Una tabla que puede seguir en otra hoja; la primera fila son los títulos."""
    tabla = Table(filas, colWidths=anchos, repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("LINEABOVE", (0, 0), (-1, 0), 2, ORO),
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINEA),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return tabla


def generar_ficha(ficha: Ficha, pagina: str) -> bytes:
    """El PDF con los datos, cómo pagar y la ``pagina`` donde se avisa."""
    vence = timezone.localtime(ficha.vence)
    cuenta = cuenta_puesta()
    matricula = " y tu matrícula" if ficha.alumno else ""
    quien = ficha.pagador
    renglones = list(ficha.renglones.all())
    # Con una sola cosa basta su nombre: el precio ya es el monto exacto.
    una = len(renglones) == 1 and renglones[0].cantidad == 1
    cobra = (
        [ficha.concepto]
        if una
        else [
            f"{r}, ${r.precio:,.2f} c/u"
            if r.cantidad > 1
            else f"{r.nombre}: ${r.precio:,.2f}"
            for r in renglones
        ]
    )
    filas = [
        *(("" if n else "Concepto", texto, DATO) for n, texto in enumerate(cobra)),
        (
            ficha.get_tipo_display(),
            f"{quien.nombre} ({quien.matricula})" if quien.matricula else quien.nombre,
            DATO,
        ),
        ("Monto exacto", f"${ficha.monto:,.2f} MXN", GRANDE),
        ("Paga antes del", f"{fecha_larga(vence)}, {vence:%H:%M} h", DATO),
        ("Banco", "Banorte", DATO),
        ("Beneficiario", cuenta["beneficiario"], DATO),
        ("CLABE", cuenta["clabe"], GRANDE),
        ("Cuenta", cuenta["numero"], GRANDE),
        ("Número de ficha", ficha.referencia, DATO),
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
    beca = (
        "<b>¿Es para una beca?</b> Antes de pagar, acude con tu secretaria para "
        "solicitarla como tal y lleva la convocatoria de la beca."
    )
    contenido = [
        Paragraph("Ficha de pago", TITULO),
        Spacer(1, 6),
        tabla,
        Paragraph("Cómo pagar", SUBTITULO),
        Paragraph(
            "Transfiere el monto exacto por <b>SPEI</b> a la CLABE. Si prefieres, "
            "deposítalo a la cuenta en <b>ventanilla o practicaja</b> de Banorte: "
            f"atrás del ticket escribe tu nombre{matricula}, o fírmalo por enfrente, "
            "y guárdalo.",
            TEXTO,
        ),
        *([Spacer(1, 6), Paragraph(beca, TEXTO)] if ficha.documento else []),
        Spacer(1, 10),
        _aviso(ficha, pagina),
        Spacer(1, 6),
        Paragraph(
            "Esta ficha no comprueba el pago: lo valida la Facultad.",
            ETIQUETA,
        ),
    ]
    return hoja_membretada(f"Ficha de pago {ficha.referencia}", contenido)
