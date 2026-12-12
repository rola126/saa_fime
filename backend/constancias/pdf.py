"""Generación del PDF firmado, con sello digital y código QR."""

import io

import qrcode
from django.conf import settings
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph


class _Seguro(dict):
    """Deja intactas las variables desconocidas de la plantilla."""

    def __missing__(self, k):
        return "{" + k + "}"


def render_cuerpo(doc):
    """Rellena la plantilla del tipo de documento con los datos del alumno."""
    d = doc.datos
    return doc.tipo.cuerpo.format_map(
        _Seguro(
            nombre=d.get("nombre", ""),
            matricula=d.get("matricula", ""),
            carrera=d.get("carrera", ""),
            semestre=d.get("semestre", ""),
            promedio=d.get("promedio", ""),
            periodo=doc.periodo,
            folio=doc.folio,
            fecha=doc.fecha.strftime("%d/%m/%Y"),
        )
    )


def url_verificacion(doc):
    """URL pública que abre el código QR del documento."""
    return f"{settings.VERIFY_BASE_URL.rstrip('/')}/{doc.folio}"


def generar_pdf(doc) -> bytes:
    """Dibuja el documento y devuelve los bytes del PDF."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    w, h = letter

    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(w / 2, h - 2.5 * cm, settings.INSTITUCION)
    c.setFont("Helvetica", 11)
    c.drawCentredString(w / 2, h - 3.2 * cm, settings.DEPENDENCIA)
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(w / 2, h - 5 * cm, doc.tipo.nombre.upper())
    c.setFont("Helvetica", 9)
    c.drawRightString(w - 2.5 * cm, h - 6 * cm, f"Folio: {doc.folio}")

    estilo = ParagraphStyle(
        "cuerpo", fontName="Helvetica", fontSize=12, leading=20, alignment=4
    )
    texto = render_cuerpo(doc).replace("\n", "<br/>")
    p = Paragraph(texto, estilo)
    pw, ph = p.wrap(w - 5 * cm, h)
    p.drawOn(c, 2.5 * cm, h - 7 * cm - ph)

    # Firmante
    y = 8 * cm
    c.line(w / 2 - 4 * cm, y, w / 2 + 4 * cm, y)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(w / 2, y - 0.6 * cm, settings.FIRMANTE_NOMBRE)
    c.setFont("Helvetica", 10)
    c.drawCentredString(w / 2, y - 1.2 * cm, settings.FIRMANTE_CARGO)

    # Sello digital + QR
    img = qrcode.make(url_verificacion(doc)).convert("RGB")
    c.drawImage(ImageReader(img), 2.5 * cm, 2 * cm, 3.2 * cm, 3.2 * cm)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(6.1 * cm, 5 * cm, "SELLO DIGITAL")
    c.setFont("Courier", 7)
    sello = doc.sello
    for i in range(0, min(len(sello), 240), 60):
        c.drawString(6.1 * cm, 4.5 * cm - (i // 60) * 0.35 * cm, sello[i : i + 60])
    c.setFont("Helvetica", 7)
    c.drawString(6.1 * cm, 2.6 * cm, f"Huella SHA-256: {doc.huella[:32]}...")
    c.drawString(
        6.1 * cm, 2.2 * cm, f"Verifique su autenticidad: {url_verificacion(doc)}"
    )
    c.showPage()
    c.save()
    return buf.getvalue()
