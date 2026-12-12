"""Generación del PDF firmado con el membrete de la FIME, sello digital y QR."""

import io
import re
import textwrap
from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape

import qrcode
from django.conf import settings
from django.utils import timezone
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Frame, Paragraph, Spacer

AZUL = HexColor("#34479b")  # azul del escudo UAdeC
GRIS = HexColor("#555555")
FONDO = HexColor("#f1f3f6")
NEGRO = HexColor("#000000")
ANCHO, ALTO = letter
MARGEN_X = 3.0 * cm  # igual que el Word del membrete
MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


class TextoMuyLargoError(ValueError):
    """El texto del documento no cabe en una página."""


class _Seguro(dict):
    """Deja intactas las variables desconocidas de la plantilla."""

    def __missing__(self, k):
        return "{" + k + "}"


def caracteres_no_imprimibles(texto: str) -> str:
    """Caracteres de ``texto`` que la fuente del PDF (Helvetica, Latin-1) no dibuja."""
    raros = []
    for caracter in texto:
        try:
            caracter.encode("cp1252")
        except UnicodeEncodeError:
            if caracter not in raros:
                raros.append(caracter)
    return "".join(raros)


def _sin_huerfana(texto: str) -> str:
    """Une las dos últimas palabras con un espacio duro (sin línea de una palabra)."""
    return re.sub(r" (?=[^ ]+$)", "\u00a0", texto)


def fecha_larga(fecha) -> str:
    """Formatea una fecha como ``11 de diciembre de 2026`` (en hora local)."""
    if isinstance(fecha, datetime):
        fecha = timezone.localtime(fecha)
    return f"{fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}"


def _valores(doc) -> dict[str, str]:
    """Valores sin escapar disponibles para la plantilla."""
    valores = {k: str(v) for k, v in doc.datos.items()}
    for campo in doc.tipo.campos.all():
        if campo.tipo == "fecha" and valores.get(campo.clave):
            valores[campo.clave] = fecha_larga(date.fromisoformat(valores[campo.clave]))
    valores.update(folio=doc.folio, fecha=fecha_larga(doc.fecha))
    return valores


_BLOQUE_OPCIONAL = re.compile(r"\[si:(\w+)\](.*?)\[/si\]", re.DOTALL)


def render_cuerpo(doc):
    """Rellena la plantilla del tipo de documento con los datos capturados.

    Un fragmento ``[si:clave]...[/si]`` solo sale si ese campo se llenó. Los
    valores capturados se escapan: la plantilla admite marcas (``<b>``) pero un
    valor con ``<`` o ``&`` nunca debe interpretarse como marcado.
    """
    valores = _valores(doc)
    texto = _BLOQUE_OPCIONAL.sub(
        lambda m: m.group(2) if valores.get(m.group(1)) else "", doc.tipo.cuerpo
    )
    return texto.format_map(_Seguro({k: escape(v) for k, v in valores.items()}))


def url_verificacion(doc):
    """URL pública que abre el código QR del documento."""
    return f"{settings.VERIFY_BASE_URL.rstrip('/')}/{doc.folio}"


def _imagen(ajuste: str):
    """Carga la imagen cuya ruta está en el ajuste ``ajuste`` (o None)."""
    ruta = getattr(settings, ajuste, "")
    if ruta and Path(ruta).is_file():
        return ImageReader(str(ruta))
    return None


def _dibujar(c, imagen, x, y_sup, max_ancho, max_alto, derecha=False):
    """Dibuja ``imagen`` escalada dentro de la caja dada, anclada arriba."""
    ancho, alto = imagen.getSize()
    escala = min(max_ancho / ancho, max_alto / alto)
    w, h = ancho * escala, alto * escala
    c.drawImage(imagen, x - w if derecha else x, y_sup - h, w, h, mask="auto")


def _membrete(c):
    """Logo UAdeC (izq.), logo FIME (der.) o su nombre en texto, y línea superior."""
    universidad = _imagen("LOGO_PATH")
    if universidad:
        _dibujar(c, universidad, 0.7 * cm, ALTO - 0.5 * cm, 5.5 * cm, 2.5 * cm)
    facultad = _imagen("LOGO_FACULTAD_PATH")
    if facultad:
        _dibujar(
            c, facultad, ANCHO - 1.2 * cm, ALTO - 0.4 * cm, 2.7 * cm, 2.7 * cm, True
        )
    else:  # sin logo de la facultad se usa su nombre, como en el Word
        c.setFillColor(AZUL)
        c.setFont("Helvetica-Bold", 9)
        c.drawRightString(
            ANCHO - MARGEN_X + 0.5 * cm, ALTO - 1.9 * cm, settings.DEPENDENCIA.upper()
        )
    c.setStrokeColor(AZUL)
    c.setLineWidth(1.2)
    c.line(0, ALTO - 3.3 * cm, ANCHO, ALTO - 3.3 * cm)


def _pie(c):
    """Línea inferior y dirección de la facultad."""
    c.setStrokeColor(AZUL)
    c.setLineWidth(1.2)
    c.line(0, 2.1 * cm, ANCHO, 2.1 * cm)
    c.setFillColor(GRIS)
    c.setFont("Helvetica", 8)
    lineas = settings.PIE_DIRECCION.split("|")
    for i, linea in enumerate(lineas):
        c.drawCentredString(ANCHO / 2, 1.55 * cm - i * 0.38 * cm, linea.strip())


def _estilos():
    """Estilos de párrafo del cuerpo (Helvetica ≈ Arial del Word)."""
    base = {"fontName": "Helvetica", "fontSize": 11.5, "leading": 18}
    return {
        "fecha": ParagraphStyle("fecha", alignment=TA_RIGHT, **base),
        "titulo": ParagraphStyle(
            "titulo",
            alignment=TA_CENTER,
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=20,
        ),
        "folio": ParagraphStyle(
            "folio",
            alignment=TA_RIGHT,
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=GRIS,
        ),
        "cuerpo": ParagraphStyle("cuerpo", alignment=TA_JUSTIFY, spaceAfter=10, **base),
        "centro": ParagraphStyle("centro", alignment=TA_CENTER, **base),
        "centro_b": ParagraphStyle(
            "centro_b", alignment=TA_CENTER, **{**base, "fontName": "Helvetica-Bold"}
        ),
    }


def _contenido(doc):
    """Lista de elementos del texto: fecha, título, cuerpo y firmante."""
    e = _estilos()
    piezas = [
        Paragraph(f"{escape(settings.CIUDAD)}, {fecha_larga(doc.fecha)}.", e["fecha"]),
        Spacer(1, 0.9 * cm),
        Paragraph(escape(doc.tipo.nombre.upper()), e["titulo"]),
        Paragraph(f"Folio: {doc.folio}", e["folio"]),
        Spacer(1, 0.7 * cm),
    ]
    for bloque in render_cuerpo(doc).split("\n\n"):
        texto = _sin_huerfana(bloque.strip()).replace("\n", "<br/>")
        piezas.append(Paragraph(texto, e["cuerpo"]))
    piezas += [
        Spacer(1, 0.6 * cm),
        Paragraph("ATENTAMENTE", e["centro_b"]),
        Spacer(1, 1.7 * cm),
        Paragraph(escape(settings.FIRMANTE_NOMBRE), e["centro_b"]),
        Paragraph(escape(settings.FIRMANTE_CARGO), e["centro"]),
    ]
    return piezas


def _sello(c, doc):
    """Recuadro con QR, sello digital, huella y URL de verificación."""
    base, alto_caja = 2.5 * cm, 4.3 * cm
    ancho_caja = ANCHO - 2 * MARGEN_X
    c.setFillColor(FONDO)
    c.setStrokeColor(HexColor("#c9ced6"))
    c.setLineWidth(0.6)
    c.roundRect(MARGEN_X, base, ancho_caja, alto_caja, 6, fill=1, stroke=1)

    qr = qrcode.make(url_verificacion(doc)).convert("RGB")
    c.drawImage(
        ImageReader(qr), MARGEN_X + 0.3 * cm, base + 0.65 * cm, 3.0 * cm, 3.0 * cm
    )

    x = MARGEN_X + 3.7 * cm
    y = base + alto_caja - 0.6 * cm
    c.setFillColor(AZUL)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(x, y, "SELLO DIGITAL (Ed25519)")
    c.setFillColor(HexColor("#222222"))
    c.setFont("Courier", 6.8)
    y -= 0.45 * cm
    for linea in textwrap.wrap(doc.sello, 46):
        c.drawString(x, y, linea)
        y -= 0.3 * cm
    c.setFont("Helvetica-Bold", 6.8)
    y -= 0.1 * cm
    c.drawString(x, y, "Huella SHA-256:")
    c.setFont("Courier", 6.3)
    for linea in textwrap.wrap(doc.huella, 46):
        y -= 0.3 * cm
        c.drawString(x, y, linea)
    c.setFont("Helvetica", 6.8)
    y -= 0.45 * cm
    c.drawString(x, y, "Verifique su autenticidad escaneando el QR o en:")
    c.setFillColor(AZUL)
    c.drawString(x, y - 0.3 * cm, url_verificacion(doc))


def generar_pdf(doc) -> bytes:
    """Dibuja el documento y devuelve los bytes del PDF."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setTitle(f"{doc.tipo.nombre} {doc.folio}")
    c.setAuthor(settings.DEPENDENCIA)
    _membrete(c)
    _pie(c)
    _sello(c, doc)

    # Zona de texto: entre el membrete y el recuadro del sello.
    y_inf = 7.1 * cm
    marco = Frame(
        MARGEN_X,
        y_inf,
        ANCHO - 2 * MARGEN_X,
        ALTO - 4.0 * cm - y_inf,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    elementos = _contenido(doc)
    marco.addFromList(elementos, c)
    if elementos:
        msg = "El texto del documento no cabe en una página; acórtalo."
        raise TextoMuyLargoError(msg)
    c.showPage()
    c.save()
    return buf.getvalue()
