"""Generación del PDF con el membrete de la FIME, código de verificación y QR."""

import io
import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

import qrcode
from django.conf import settings
from django.utils import timezone
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Frame, Paragraph, Spacer, Table, TableStyle
from reportlab.platypus import Image as ImagenPdf
from reportlab.platypus.flowables import Flowable, HRFlowable

AZUL = HexColor("#3251AC")  # azul de las franjas del Word oficial
ORO = HexColor("#BF9B4C")  # franja dorada del pie
GRIS = HexColor("#5b6372")
TINTA = HexColor("#1c2233")  # texto: casi negro, más suave que el negro puro
LINEA = HexColor("#d9dee8")  # filetes y bordes
TARJETA = HexColor("#f5f7fb")  # fondo de las fichas
BLANCO = HexColor("#ffffff")
NEGRO = HexColor("#000000")
ANCHO, ALTO = letter
MARGEN_X = 3.0 * cm  # igual que el Word del membrete
# Composición del cuerpo (diseño «premium»): Helvetica 10.5 pt con interlineado de
# 15.5 pt y títulos en Times. Si el texto no cabe en la hoja se aprieta el
# interlineado por pasos (1.0 = el de diseño; 0.82 equivale a interlineado sencillo).
FUENTE = 10.5
RENGLON = 15.5
FACTORES_RENGLON = (1.0, 0.94, 0.88, 0.82)
# Formato «sencillo» (para enviar por correo): letra más grande, legible en el celular.
FUENTE_SENCILLO = 11.5
RENGLON_SENCILLO = 17
TOPE_CUERPO_CM = 3.35  # margen superior del Word (1900 twips)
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


def rango_de_fechas(inicio: date, fin: date | None = None) -> str:
    """Un día o un periodo, como se escribe en español, sin repetir lo común.

    ``10 de diciembre de 2026``, ``del 7 al 11 de diciembre de 2026``,
    ``del 28 de noviembre al 2 de diciembre de 2026`` o, si cambia el año,
    ``del 30 de diciembre de 2026 al 2 de enero de 2027``.
    """
    if fin is None or fin == inicio:
        return fecha_larga(inicio)
    if (inicio.year, inicio.month) == (fin.year, fin.month):
        return f"del {inicio.day} al {fecha_larga(fin)}"
    if inicio.year == fin.year:
        return f"del {inicio.day} de {MESES[inicio.month - 1]} al {fecha_larga(fin)}"
    return f"del {fecha_larga(inicio)} al {fecha_larga(fin)}"


def mes_anio_largo(valor: str) -> str:
    """``2026-06`` -> ``junio de 2026`` (acepta también ``2026-06-30``)."""
    anio, mes = valor[:7].split("-")
    return f"{MESES[int(mes) - 1]} de {anio}"


def texto_de(semestre: str) -> str:
    """Un ciclo, como se lee: ``2027-1`` -> ``Enero – junio 2027``.

    Con una V, lo que va al terminar: ``2027-1V`` -> ``Verano 2027``.
    """
    anio, mitad = semestre.split("-")
    nombres = {"1": "Enero – junio", "1V": "Verano", "2V": "Invierno"}
    return f"{nombres.get(mitad, 'Agosto – diciembre')} {anio}"


def _valores(doc) -> dict[str, str]:
    """Valores sin escapar disponibles para la plantilla."""
    valores = {k: str(v) for k, v in doc.datos.items()}
    for campo in doc.tipo.campos.all():
        if campo.clave not in doc.datos and campo.valor_inicial:
            valores[campo.clave] = campo.valor_inicial  # emitido antes del campo
        if campo.tipo == "fecha" and valores.get(campo.clave):
            valores[campo.clave] = fecha_larga(date.fromisoformat(valores[campo.clave]))
        if campo.tipo == "mes_anio" and valores.get(campo.clave):
            valores[campo.clave] = mes_anio_largo(valores[campo.clave])
        if campo.tipo == "ciclo" and valores.get(campo.clave):
            valores[campo.clave] = texto_de(valores[campo.clave])
    if valores.get("fecha_inicio"):  # justificante: «del 7 al 11 de diciembre de 2026»
        valores["rango_fechas"] = rango_de_fechas(
            date.fromisoformat(doc.datos["fecha_inicio"]),
            date.fromisoformat(doc.datos["fecha_fin"])
            if doc.datos.get("fecha_fin")
            else None,
        )
    valores.update(
        folio=doc.folio or "",
        fecha=fecha_larga(doc.fecha),
        institucion=settings.INSTITUCION,
        dependencia=settings.DEPENDENCIA,
        unidad=settings.UNIDAD,
    )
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
    """URL pública que abre el código QR del documento (lleva su código)."""
    return f"{settings.VERIFY_BASE_URL.rstrip('/')}/{doc.codigo}"


TAMANOS_NOMBRE = (16, 15, 14, 13, 12)  # pt: baja de tamaño si es larguísimo
RENGLONES_NOMBRE = 3  # hasta aquí se conserva el tamaño; más largo, se achica
RELLENO_FICHA = (10, 6)  # izquierdo (junto a la barra dorada) y derecho, en pt
FOTO_ANCHO, FOTO_ALTO = 2.5 * cm, 3.0 * cm  # tamaño infantil, junto al nombre
SEPARACION_FOTO = 0.45 * cm  # entre el texto del interesado y su fotografía
TITULO_MINIMO = 17  # pt: límite al que se achica un título largo
DPI_LOGOS = 300  # calidad de impresión; el archivo pesa mucho menos que el original
# Caja del logo de la facultad (horizontal: FIME y «Unidad Norte UAdeC» debajo). Con el
# alto disponible sobre la franja del membrete, un logo de 1.62:1 mide ~3.7 cm de ancho.
LOGO_FACULTAD_ALTO_CM = 2.3
LOGO_FACULTAD_ANCHO_CM = 4.0
LOGO_FACULTAD_ARRIBA_CM = 0.4
# Logo de la universidad: la caja es la del Word, pero se sube 0.3 cm (en el Word está
# a 0.506) porque su imagen trae un margen transparente y lo visible tocaba la franja.
LOGO_UNIVERSIDAD_ANCHO_CM = 5.5
LOGO_UNIVERSIDAD_ALTO_CM = 2.519
LOGO_UNIVERSIDAD_ARRIBA_CM = 0.2
FRANJA_MEMBRETE_CM = 2.81  # distancia de la franja azul al borde superior de la hoja


def escape(texto: str) -> str:
    """Escapa ``& < >`` para el marcado de los párrafos de ReportLab.

    Solo transforma texto; no se analiza XML en ninguna parte del sistema.
    """
    return texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


@lru_cache(maxsize=8)
def _logo_reducido(ruta: str, modificado: float, ancho_cm: float) -> bytes:
    """PNG del logo a ``DPI_LOGOS`` para el tamaño en que se dibuja (con su caché).

    Los logos originales son mucho más grandes de lo que se ve en la hoja y cada
    PDF emitido se guarda completo, así que se reducen una sola vez.
    """
    with Image.open(ruta) as original:
        logo = original.convert("RGBA")
    lado = round(ancho_cm / 2.54 * DPI_LOGOS)
    if logo.width > lado:
        logo = logo.resize(
            (lado, round(logo.height * lado / logo.width)), Image.LANCZOS
        )
    salida = io.BytesIO()
    logo.save(salida, "PNG", optimize=True)
    return salida.getvalue()


def _imagen(ajuste: str, ancho_cm: float):
    """Carga la imagen cuya ruta está en el ajuste ``ajuste`` (o None)."""
    ruta = getattr(settings, ajuste, "")
    if ruta and Path(ruta).is_file():
        modificado = Path(ruta).stat().st_mtime
        return ImageReader(io.BytesIO(_logo_reducido(str(ruta), modificado, ancho_cm)))
    return None


def _dibujar(c, imagen, x, y_sup, max_ancho, max_alto, derecha=False):
    """Dibuja ``imagen`` escalada dentro de la caja dada, anclada arriba."""
    ancho, alto = imagen.getSize()
    escala = min(max_ancho / ancho, max_alto / alto)
    w, h = ancho * escala, alto * escala
    c.drawImage(imagen, x - w if derecha else x, y_sup - h, w, h, mask="auto")


def _y(desde_arriba_cm: float) -> float:
    """Convierte una medida desde el borde superior de la hoja a coordenada PDF."""
    return ALTO - desde_arriba_cm * cm


def _franja(c, arriba_cm: float, grosor_cm: float, color):
    """Franja de color de lado a lado de la hoja (``arriba_cm`` desde el borde)."""
    c.setFillColor(color)
    c.rect(0, _y(arriba_cm + grosor_cm), ANCHO, grosor_cm * cm, stroke=0, fill=1)


def membrete(c):
    """Membrete del Word oficial: logo UAdeC, logo FIME y franja azul gruesa.

    Medidas tomadas del encabezado del Word (en cm desde la esquina superior
    izquierda): logo UAdeC en (0.748, 0.506; aquí se sube a 0.2) de 5.5 x 2.519 y
    franja azul de 0.127 de grosor a 2.81 del borde superior.
    """
    universidad = _imagen("LOGO_PATH", LOGO_UNIVERSIDAD_ANCHO_CM)
    if universidad:
        _dibujar(
            c,
            universidad,
            0.748 * cm,
            _y(LOGO_UNIVERSIDAD_ARRIBA_CM),
            LOGO_UNIVERSIDAD_ANCHO_CM * cm,
            LOGO_UNIVERSIDAD_ALTO_CM * cm,
        )
    facultad = _imagen("LOGO_FACULTAD_PATH", LOGO_FACULTAD_ANCHO_CM)
    if facultad:  # cabe sobre la franja: 0.4 + 2.3 = 2.7 < 2.81
        _dibujar(
            c,
            facultad,
            ANCHO - 1.2 * cm,
            _y(LOGO_FACULTAD_ARRIBA_CM),
            LOGO_FACULTAD_ANCHO_CM * cm,
            LOGO_FACULTAD_ALTO_CM * cm,
            True,
        )
    else:  # sin logo de la facultad: su nombre, como en el Word
        c.setFillColor(NEGRO)
        c.setFont("Helvetica-Bold", 12)
        c.drawRightString(ANCHO - 1.27 * cm, _y(1.64), settings.DEPENDENCIA.upper())
    _franja(c, FRANJA_MEMBRETE_CM, 0.127, AZUL)


def pie(c):
    """Pie del Word oficial: franja azul, franja dorada y la dirección centrada.

    Medidas del pie del Word (cm desde el borde superior): franja azul de 0.153
    a 25.35, dorada de 0.125 a 25.57, y las líneas de texto (Arial 10 pt, con
    interlineado de 11.5 pt) con su línea base a 26.206 y 26.61.
    """
    _franja(c, 25.35, 0.153, AZUL)
    _franja(c, 25.57, 0.125, ORO)
    c.setFillColor(NEGRO)
    c.setFont("Helvetica", 10)
    for i, linea in enumerate(settings.PIE_DIRECCION.split("|")):
        c.drawCentredString(ANCHO / 2, _y(26.206 + i * 0.4064), linea.strip())


class _Rotulo(Flowable):
    """Línea de texto con espacio entre letras (los párrafos no lo traen)."""

    def __init__(self, texto, fuente, tamano, color, espacio, alinear="left"):
        super().__init__()
        self.texto, self.fuente, self.tamano = texto, fuente, tamano
        self.color, self.espacio, self.alinear = color, espacio, alinear
        self.ancho = 0

    def wrap(self, ancho, alto):
        """Ocupa todo el ancho y una línea de alto."""
        self.ancho = ancho
        return ancho, self.tamano * 1.3

    def draw(self):
        """Dibuja el texto alineado, con el espaciado entre letras."""
        medida = stringWidth(self.texto, self.fuente, self.tamano)
        medida += self.espacio * (len(self.texto) - 1)
        x = {"left": 0, "center": (self.ancho - medida) / 2}[self.alinear]
        self.canv.saveState()  # el espaciado no debe pasar al texto siguiente
        texto = self.canv.beginText(x, self.tamano * 0.28)
        texto.setFont(self.fuente, self.tamano)
        texto.setFillColor(self.color)
        texto.setCharSpace(self.espacio)
        texto.textOut(self.texto)
        self.canv.drawText(texto)
        self.canv.restoreState()


def _estilos(factor: float = 1.0, *, sencillo: bool = False):
    """Estilos de párrafo del cuerpo (más grandes y sin justificar en el sencillo)."""
    renglon = (RENGLON_SENCILLO if sencillo else RENGLON) * factor
    base = {
        "fontName": "Helvetica",
        "fontSize": FUENTE_SENCILLO if sencillo else FUENTE,
        "leading": renglon,
        "textColor": TINTA,
    }
    centro = {**base, "alignment": TA_CENTER}
    return {
        "fecha": ParagraphStyle(
            "fecha", **{**base, "fontSize": 9.5, "textColor": GRIS}, alignment=TA_RIGHT
        ),
        "titulo": ParagraphStyle(
            "titulo",
            fontName="Times-Roman",
            fontSize=21,
            leading=24,
            textColor=AZUL,
        ),
        "folio_rotulo": ParagraphStyle(
            "folio_rotulo",
            fontName="Helvetica",
            fontSize=6.5,
            leading=8,
            textColor=GRIS,
            alignment=TA_RIGHT,
        ),
        "folio": ParagraphStyle(
            "folio",
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=12.5,
            textColor=AZUL,
            alignment=TA_RIGHT,
        ),
        # Los bloques se separan por un espacio de poco más de medio renglón.
        "cuerpo": ParagraphStyle(
            "cuerpo",
            **base,
            alignment=TA_LEFT if sencillo else TA_JUSTIFY,
            spaceAfter=0.5 * renglon,
        ),
        "dest_rotulo": ParagraphStyle(
            "dest_rotulo",
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=10,
            textColor=GRIS,
        ),
        "dest_valor": ParagraphStyle(
            "dest_valor",
            fontName="Helvetica-Bold",
            fontSize=11.5,
            leading=15,
            textColor=TINTA,
        ),
        "dest_principal": ParagraphStyle(
            "dest_principal",
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=19,
            textColor=AZUL,
        ),
        "nombre": ParagraphStyle(
            "nombre", fontName="Times-Bold", fontSize=16, leading=19, textColor=TINTA
        ),
        "matricula": ParagraphStyle(
            "matricula",
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=GRIS,
        ),
        "celda": ParagraphStyle(
            "celda", fontName="Helvetica", fontSize=9, leading=11.5, textColor=GRIS
        ),
        "celda_b": ParagraphStyle(
            "celda_b",
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=12,
            textColor=TINTA,
        ),
        "lema": ParagraphStyle(
            "lema", **{**centro, "fontName": "Times-Italic", "fontSize": 12.5}
        ),
        "firmante": ParagraphStyle(
            "firmante", **{**centro, "fontName": "Helvetica-Bold", "fontSize": 11}
        ),
        "cargo": ParagraphStyle("cargo", **{**centro, "fontSize": 9.5, "leading": 13}),
    }


def _nombre_completo(texto: str, estilo, ancho: float):
    """Párrafo del nombre; si es larguísimo, achica la letra para que nunca se corte.

    El nombre se imprime siempre completo, nunca se acorta. Mientras pase de
    ``RENGLONES_NOMBRE`` renglones baja de tamaño (de 16 a 12 pt); si aun así
    es más largo, se queda en el mínimo con los renglones que necesite, y es la
    prueba de emisión (que la hoja quepa) la que decide si se puede emitir.
    """
    for tamano in TAMANOS_NOMBRE:
        estilo_ajustado = ParagraphStyle(
            "nombre_ajustado",
            parent=estilo,
            fontSize=tamano,
            leading=round(tamano * 1.19),
        )
        parrafo = Paragraph(texto, estilo_ajustado)
        parrafo.wrap(ancho, 10_000)
        if len(parrafo.blPara.lines) <= RENGLONES_NOMBRE:
            break
    return parrafo


def _foto_de(doc) -> bytes | None:
    """JPEG de la fotografía con que se emite el documento (``None`` si no lleva)."""
    foto = getattr(doc, "foto", None)  # relación inversa: no existe si no hay foto
    return bytes(foto.imagen) if foto else None


def _ficha(bloque: str, e, foto: bytes | None = None):
    """Destacado del interesado: la primera línea es el nombre y el resto, datos.

    Con ``foto`` va su fotografía a la derecha y el texto, centrado a su altura.
    """
    lineas = [linea.strip()[1:].strip() for linea in bloque.splitlines()]
    ancho_ficha = ANCHO - 2 * MARGEN_X
    ancho_texto = ancho_ficha - (FOTO_ANCHO if foto else 0)
    derecho = RELLENO_FICHA[1] + (SEPARACION_FOTO if foto else 0)
    ancho_nombre = ancho_texto - RELLENO_FICHA[0] - derecho  # lo que de verdad queda
    texto = [_nombre_completo(lineas[0], e["nombre"], ancho_nombre)]
    texto += [Paragraph(linea, e["matricula"]) for linea in lineas[1:]]
    estilo = [
        ("LINEBEFORE", (0, 0), (0, -1), 2.4, ORO),
        ("LEFTPADDING", (0, 0), (0, -1), RELLENO_FICHA[0]),
        ("RIGHTPADDING", (0, 0), (0, -1), derecho),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
    ]
    if foto:
        retrato = ImagenPdf(io.BytesIO(foto), FOTO_ANCHO, FOTO_ALTO)
        ficha = Table(
            [[texto, retrato]], colWidths=[ancho_texto, FOTO_ANCHO], hAlign="LEFT"
        )
        estilo += [
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (1, 0), (1, 0), 0),
            ("RIGHTPADDING", (1, 0), (1, 0), 0),
            ("BOX", (1, 0), (1, 0), 0.6, LINEA),
        ]
    else:
        ficha = Table([[t] for t in texto], colWidths=[ancho_ficha], hAlign="LEFT")
    ficha.setStyle(TableStyle(estilo))
    return ficha


def _destacados(bloque: str, e):
    """Recuadro de datos grandes: cada línea ``! Etiqueta | valor`` es un dato.

    El primero es el principal (más grande y en azul); los demás, de tamaño normal.
    """
    filas = []
    for i, linea in enumerate(bloque.splitlines()):
        etiqueta, _, valor = linea.strip()[1:].partition("|")
        valor = valor.strip()
        if valor and not valor.startswith("<"):
            valor = valor[0].upper() + valor[1:]
        estilo = e["dest_principal" if i == 0 else "dest_valor"]
        filas.append(
            [
                [
                    Paragraph(etiqueta.strip().upper(), e["dest_rotulo"]),
                    Paragraph(valor, estilo),
                ]
            ]
        )
    tabla = Table(filas, colWidths=[ANCHO - 2 * MARGEN_X], hAlign="LEFT")
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), TARJETA),
                ("BOX", (0, 0), (-1, -1), 0.5, LINEA),
                ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINEA),
                ("LINEBEFORE", (0, 0), (0, -1), 2.4, AZUL),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return tabla


def _tabla(bloque: str, e):
    """Ficha de datos: cada línea ``| etiqueta | valor |`` es una fila."""
    filas = []
    for linea in bloque.splitlines():
        etiqueta, _, valor = linea.strip().strip("|").partition("|")
        valor = valor.strip()
        if valor and not valor.startswith("<"):
            valor = valor[0].upper() + valor[1:]
        filas.append(
            [Paragraph(etiqueta.strip(), e["celda"]), Paragraph(valor, e["celda_b"])]
        )
    ancho = ANCHO - 2 * MARGEN_X
    tabla = Table(filas, colWidths=[6.0 * cm, ancho - 6.0 * cm], hAlign="LEFT")
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), TARJETA),
                ("BOX", (0, 0), (-1, -1), 0.5, LINEA),
                ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINEA),
                ("LINEBEFORE", (0, 0), (0, -1), 2.4, AZUL),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 2.6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
            ]
        )
    )
    return tabla


def _bloques(doc, e, renglon: float):
    """Convierte el texto de la plantilla en elementos (párrafos, títulos, fichas).

    Los bloques se separan con una línea en blanco. Un bloque cuyas líneas
    empiezan con ``|`` es una ficha de datos, con ``>`` el destacado del
    interesado, con ``!`` un recuadro de datos grandes y con ``# `` un subtítulo;
    el resto son párrafos.
    """
    hueco = Spacer(1, 0.5 * renglon)
    foto = _foto_de(doc)
    for bloque in render_cuerpo(doc).split("\n\n"):
        texto = bloque.strip()
        if not texto:
            continue
        lineas = [linea.strip() for linea in texto.splitlines()]
        if all(linea.startswith("|") for linea in lineas):
            yield _tabla(texto, e)
            yield hueco
        elif all(linea.startswith("!") for linea in lineas):
            yield _destacados(texto, e)
            yield hueco
        elif all(linea.startswith(">") for linea in lineas):
            yield _ficha(texto, e, foto)
            foto = None  # una sola fotografía por documento
            yield hueco
        elif texto.startswith("# "):
            yield Spacer(1, 0.15 * renglon)
            yield _Rotulo(texto[2:].strip().upper(), "Helvetica-Bold", 8.5, AZUL, 0.9)
            yield Spacer(1, 0.3 * renglon)
        else:
            parrafo = _sin_huerfana(texto).replace("\n", "<br/>")
            yield Paragraph(parrafo, e["cuerpo"])


def _titulo_en_un_renglon(texto, estilo, ancho):
    """Estilo del título, más chico si hace falta para que quepa en un renglón.

    Un nombre largo («Constancia de Terminación de Estudios») se achica hasta
    ``TITULO_MINIMO``; si ni así cabe, el título se parte en dos renglones.
    """
    tamano = estilo.fontSize
    while (
        tamano > TITULO_MINIMO and stringWidth(texto, estilo.fontName, tamano) > ancho
    ):
        tamano -= 0.5
    if tamano == estilo.fontSize:
        return estilo
    return ParagraphStyle(
        "titulo_ajustado", parent=estilo, fontSize=tamano, leading=tamano + 3
    )


def _encabezado(doc, e):
    """Fecha a la derecha, título con el folio al costado y filete dorado."""
    ancho = ANCHO - 2 * MARGEN_X
    estilo = _titulo_en_un_renglon(doc.tipo.nombre, e["titulo"], ancho - 4.6 * cm)
    folio = (
        [
            Paragraph("FOLIO", e["folio_rotulo"]),
            Paragraph(escape(doc.folio), e["folio"]),
        ]
        if doc.folio
        else ""
    )
    titulo = Table(
        [[Paragraph(escape(doc.tipo.nombre), estilo), folio]],
        colWidths=[ancho - 4.6 * cm, 4.6 * cm],
        hAlign="LEFT",
    )
    titulo.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return [
        Paragraph(f"{escape(settings.CIUDAD)}, {fecha_larga(doc.fecha)}.", e["fecha"]),
        Spacer(1, 0.35 * cm),
        titulo,
        HRFlowable(
            width="100%", thickness=1.1, color=ORO, spaceBefore=2, spaceAfter=0.4 * cm
        ),
    ]


def _es_sencillo(doc) -> bool:
    """El tipo de documento usa el formato sencillo (para enviar por correo)."""
    return doc.tipo.formato == doc.tipo.Formato.SENCILLO


def _cierre(doc, e, renglon: float):
    """``ATENTAMENTE``, lema y firmante (su nombre solo si el tipo lo tiene)."""
    piezas = [
        Spacer(1, 0.25 * renglon),
        _Rotulo("ATENTAMENTE", "Helvetica-Bold", 9.5, TINTA, 2.2, "center"),
    ]
    if settings.LEMA:
        piezas.append(Paragraph(f"\u00ab{escape(settings.LEMA)}\u00bb", e["lema"]))
    nombre, cargo = doc.tipo.firmante
    # Digital no lleva renglón de firma; sin validación sí se deja para firmar a mano.
    piezas.append(Spacer(1, (0.55 if doc.con_validacion else 1.8) * cm))
    if nombre:
        piezas.append(Paragraph(escape(nombre), e["firmante"]))
    piezas.append(Paragraph(escape(cargo), e["cargo"]))
    if copias := doc.datos.get("copias"):  # el campo «copias» va bajo la firma
        lineas = "<br/>".join(escape(copias).splitlines())
        piezas += [Spacer(1, 1.2 * cm), Paragraph(f"c.c.p. {lineas}", e["celda"])]
    return piezas


def _contenido(doc, factor: float = 1.0, qr=None):
    """Elementos del texto: encabezado, cuerpo y cierre según el formato.

    Oficial: el cierre va al final y la validación se dibuja al pie de la hoja.
    Sencillo: la tarjeta de validación va dentro del texto, debajo del cierre.
    """
    sencillo = _es_sencillo(doc)
    e = _estilos(factor, sencillo=sencillo)
    renglon = (RENGLON_SENCILLO if sencillo else RENGLON) * factor
    piezas = [
        *_encabezado(doc, e),
        *_bloques(doc, e, renglon),
        *_cierre(doc, e, renglon),
    ]
    if sencillo and doc.con_validacion:
        piezas += [
            Spacer(1, 0.7 * cm),
            _CajaValidacion(doc, qr or _qr_de(doc), ANCHO - 2 * MARGEN_X),
        ]
    return piezas


class _CajaValidacion(Flowable):
    """Tarjeta de validación del formato sencillo: QR grande y el código bien visible.

    Va justo debajo del texto (no al pie de la hoja) para que, al abrir el correo en
    el celular, lo primero que se vea después de los datos sea cómo comprobarlos.
    """

    ALTO = 3.8 * cm
    LADO_QR = 2.9 * cm

    def __init__(self, doc, qr, ancho: float):
        super().__init__()
        self.doc, self.qr, self.ancho = doc, qr, ancho

    def wrap(self, ancho_libre, alto_libre):
        """Ocupa todo el ancho y un alto fijo."""
        return self.ancho, self.ALTO

    def draw(self):
        """Dibuja la tarjeta: QR a la izquierda; a la derecha, cómo validar."""
        c, ancho, alto = self.canv, self.ancho, self.ALTO
        c.setFillColor(BLANCO)
        c.setStrokeColor(LINEA)
        c.setLineWidth(0.7)
        c.rect(0, 0, ancho, alto, fill=1, stroke=1)
        c.setFillColor(AZUL)
        c.rect(0, 0, 0.17 * cm, alto, fill=1, stroke=0)

        qr_x, qr_y = 0.6 * cm, (alto - self.LADO_QR) / 2
        c.setStrokeColor(LINEA)
        c.rect(qr_x, qr_y, self.LADO_QR, self.LADO_QR, fill=0, stroke=1)
        margen = 0.1 * cm
        c.drawImage(
            ImageReader(self.qr),
            qr_x + margen,
            qr_y + margen,
            self.LADO_QR - 2 * margen,
            self.LADO_QR - 2 * margen,
        )
        enlace = url_verificacion(self.doc)
        c.linkURL(
            enlace,
            (qr_x, qr_y, qr_x + self.LADO_QR, qr_y + self.LADO_QR),
            relative=1,
            thickness=0,
        )

        x = qr_x + self.LADO_QR + 0.7 * cm
        libre = ancho - x - 0.4 * cm
        y = alto - 0.8 * cm
        c.saveState()  # el espaciado entre letras solo vale para este rótulo
        rotulo = c.beginText(x, y)
        rotulo.setFont("Helvetica-Bold", 8.5)
        rotulo.setFillColor(AZUL)
        rotulo.setCharSpace(1.0)
        rotulo.textOut("VALIDA ESTE DOCUMENTO")
        c.drawText(rotulo)
        c.restoreState()
        y -= 0.55 * cm
        c.setFillColor(TINTA)
        c.setFont("Helvetica", 9)
        pasos = "Escanee el código QR o escriba este código en el portal:"
        for linea in simpleSplit(pasos, "Helvetica", 9, libre):
            c.drawString(x, y, linea)
            y -= 0.42 * cm
        y -= 0.3 * cm  # aire entre la indicación y el código
        c.setFont("Courier-Bold", 17)
        c.setFillColor(AZUL)
        c.drawString(x, y, self.doc.codigo_visible)
        y -= 0.6 * cm
        portal = settings.VERIFY_BASE_URL
        c.setFont("Helvetica", 8)
        c.drawString(x, y, portal)
        c.linkURL(
            enlace,
            (x, y - 0.1 * cm, x + c.stringWidth(portal, "Helvetica", 8), y + 0.35 * cm),
            relative=1,
            thickness=0,
        )
        y -= 0.42 * cm
        c.setFillColor(GRIS)
        c.setFont("Helvetica", 7)
        c.drawString(x, y, "Documento digital: no requiere firma ni impresión.")


def _validacion(c, doc, qr):
    """Tarjeta «Validación documental»: QR, código de verificación, folio y portal."""
    base, alto_caja = 2.9 * cm, 3.0 * cm  # sobre las franjas del pie
    ancho_caja = ANCHO - 2 * MARGEN_X
    c.setFillColor(BLANCO)
    c.setStrokeColor(LINEA)
    c.setLineWidth(0.7)
    c.rect(MARGEN_X, base, ancho_caja, alto_caja, fill=1, stroke=1)
    c.setFillColor(AZUL)
    c.rect(MARGEN_X, base, 0.17 * cm, alto_caja, fill=1, stroke=0)

    lado = 2.2 * cm
    qr_x = MARGEN_X + 0.55 * cm
    qr_y = base + (alto_caja - lado) / 2
    c.setStrokeColor(LINEA)
    c.rect(qr_x, qr_y, lado, lado, fill=0, stroke=1)
    c.drawImage(
        ImageReader(qr),
        qr_x + 0.1 * cm,
        qr_y + 0.1 * cm,
        lado - 0.2 * cm,
        lado - 0.2 * cm,
    )
    enlace = url_verificacion(doc)
    c.linkURL(enlace, (qr_x, qr_y, qr_x + lado, qr_y + lado), relative=0, thickness=0)

    x = MARGEN_X + 3.3 * cm
    ancho = ancho_caja - 3.3 * cm - 0.3 * cm
    y = base + alto_caja - 0.62 * cm
    c.saveState()  # el espaciado entre letras solo vale para este rótulo
    rotulo = c.beginText(x, y)
    rotulo.setFont("Helvetica-Bold", 8)
    rotulo.setFillColor(AZUL)
    rotulo.setCharSpace(1.0)
    rotulo.textOut("VALIDACIÓN DOCUMENTAL")
    c.drawText(rotulo)
    c.restoreState()
    y -= 0.45 * cm
    aviso = (
        "Documento digital: no requiere firma ni impresión. Para comprobar que es "
        "auténtico, escanee el código QR o escriba el código de verificación en el "
        "portal."
    )
    c.setFillColor(GRIS)
    c.setFont("Helvetica", 7)
    for linea in simpleSplit(aviso, "Helvetica", 7, ancho):
        c.drawString(x, y, linea)
        y -= 0.33 * cm
    y -= 0.12 * cm
    c.setFillColor(TINTA)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(x, y, "Código de verificación:")
    c.setFont("Courier-Bold", 9.5)
    c.setFillColor(AZUL)
    c.drawString(x + 3.35 * cm, y - 0.02 * cm, doc.codigo_visible)
    y -= 0.42 * cm
    c.setFont("Helvetica", 6.8)
    c.setFillColor(GRIS)
    c.drawString(x, y, "Portal:")
    c.setFillColor(AZUL)
    portal = settings.VERIFY_BASE_URL
    c.drawString(x + 1.0 * cm, y, portal)
    c.linkURL(
        enlace,
        (
            x + 1.0 * cm,
            y - 0.1 * cm,
            x + 1.0 * cm + c.stringWidth(portal, "Helvetica", 6.8),
            y + 0.3 * cm,
        ),
        relative=0,
        thickness=0,
    )


def _marca_de_muestra(c):
    """Letrero cruzado sobre toda la hoja, para que una muestra no se pueda entregar."""
    c.saveState()
    c.translate(ANCHO / 2, ALTO / 2)
    c.rotate(50)
    c.setFillColor(AZUL, alpha=0.18)
    c.setFont("Helvetica-Bold", 66)
    c.drawCentredString(0, 0.4 * cm, "VISTA PREVIA")
    c.drawCentredString(0, -2.4 * cm, "SIN VALIDEZ")
    c.restoreState()


def _componer(doc, qr, factor: float, *, muestra: bool = False) -> bytes | None:
    """Dibuja la hoja con el interlineado ``factor``; ``None`` si el texto no cabe."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setTitle(f"{doc.tipo.nombre} {doc.folio or ''}".strip())
    c.setAuthor(settings.DEPENDENCIA)
    if doc.con_validacion:
        c.setSubject(f"Código de verificación {doc.codigo_visible}")
    membrete(c)
    pie(c)
    sencillo = _es_sencillo(doc)
    if not sencillo and doc.con_validacion:
        _validacion(c, doc, qr)

    # Zona de texto: entre el membrete y la caja de validación (que en el formato
    # sencillo va dentro del texto, así que llega hasta las franjas del pie).
    y_inf = 3.2 * cm if sencillo or not doc.con_validacion else 6.2 * cm
    marco = Frame(
        MARGEN_X,
        y_inf,
        ANCHO - 2 * MARGEN_X,
        ALTO - TOPE_CUERPO_CM * cm - y_inf,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    elementos = _contenido(doc, factor, qr)
    marco.addFromList(elementos, c)
    if elementos:
        return None
    if muestra:
        _marca_de_muestra(c)
    c.showPage()
    c.save()
    return buf.getvalue()


def imagen_qr(texto: str):
    """Imagen del código QR con ese texto."""
    return qrcode.make(texto).convert("RGB")


def _qr_de(doc):
    """El código QR con la dirección de verificación del documento."""
    return imagen_qr(url_verificacion(doc))


def generar_pdf(doc, *, muestra: bool = False) -> bytes:
    """Dibuja el documento (o su ``muestra`` sin validez) y devuelve los bytes del PDF.

    Usa el interlineado del Word y, solo si el texto no cabe en la hoja, lo va
    apretando; si ni así cabe lanza ``TextoMuyLargoError``.
    """
    qr = _qr_de(doc)
    for factor in FACTORES_RENGLON:
        pdf = _componer(doc, qr, factor, muestra=muestra)
        if pdf:
            return pdf
    msg = "El texto del documento no cabe en una página; acórtalo."
    raise TextoMuyLargoError(msg)
