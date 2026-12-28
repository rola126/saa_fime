"""Generación de PDFs membretados para oficios (editor rico) y minutas."""

import io
from functools import partial

from django.conf import settings
from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus import Image as ImagenPdf

from constancias.pdf import (
    ALTO,
    ANCHO,
    AZUL,
    BLANCO,
    GRIS,
    LINEA,
    MARGEN_X,
    ORO,
    TINTA,
    TOPE_CUERPO_CM,
    _Rotulo,
    escape,
    fecha_larga,
    imagen_qr,
    membrete,
    pie,
)
from pagos.ficha import (
    ETIQUETA,
    SUBTITULO,
    TEXTO,
    TITULO,
    tabla_de_renglones,
)

from . import formato
from .models import Acuerdo, FirmaPuesto, Minuta, Oficio

FONDO_ENCABEZADO = HexColor("#F0F4FA")
ROJO_MARCA = HexColor("#8B1E24")
FIRMA_MAX_ANCHO = 4.2 * cm
FIRMA_MAX_ALTO = 1.5 * cm
ALINEACIONES = {
    "justify": TA_JUSTIFY,
    "center": TA_CENTER,
    "right": TA_RIGHT,
    "left": TA_LEFT,
}


def _parrafos(texto: str) -> list:
    bloques = []
    for linea in (texto or "").splitlines():
        limpia = linea.strip()
        if limpia:
            bloques.append(Paragraph(escape(limpia), TEXTO))
            bloques.append(Spacer(1, 5))
    return bloques


def _url_verificacion_oficio(oficio: Oficio) -> str:
    codigo = oficio.codigo or "SIN-CODIGO"
    return f"{settings.VERIFY_BASE_URL.rstrip('/')}/{codigo}"


def _imagen_firma_rgb(raw: bytes) -> tuple[io.BytesIO, float, float] | None:
    """Compone una firma PNG sobre blanco y calcula sus dimensiones en pt."""
    try:
        with Image.open(io.BytesIO(raw)) as original:
            rgba = original.convert("RGBA")
            fondo = Image.new("RGB", rgba.size, "white")
            fondo.paste(rgba, mask=rgba.getchannel("A"))
            w_px, h_px = fondo.size
            if w_px <= 0 or h_px <= 0:
                return None
            buf = io.BytesIO()
            fondo.save(buf, "PNG")
            buf.seek(0)
    except (OSError, ValueError):
        return None
    escala = min(FIRMA_MAX_ANCHO / w_px, FIRMA_MAX_ALTO / h_px)
    return buf, w_px * escala, h_px * escala


class _LienzoOficio(canvas.Canvas):
    """Dibuja membrete, pie oficial, paginación y marcas de borrador/cancelado."""

    def __init__(
        self,
        *args,
        marca_texto: str = "",
        es_cancelado: bool = False,
        titulo: str = "",  # se repite desde la segunda hoja
        **kw,
    ):
        super().__init__(*args, **kw)
        self._titulo = titulo
        self._paginas: list[dict] = []
        self._marca_texto = marca_texto
        self._es_cancelado = es_cancelado

    def showPage(self):  # noqa: N802
        self._paginas.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._paginas)
        for num, estado in enumerate(self._paginas, start=1):
            self.__dict__.update(estado)
            self._decorar_pagina(num, total)
            super().showPage()
        super().save()

    def _decorar_pagina(self, num: int, total: int) -> None:
        self.saveState()
        membrete(self)
        pie(self)
        if total > 1:
            self.setFillColor(GRIS)
            self.setFont("Helvetica", 8)
            self.drawRightString(
                ANCHO - MARGEN_X, 2.75 * cm, f"Página {num} de {total}"
            )
        if self._titulo and num > 1:
            self.setFillColor(AZUL)
            self.setFont("Helvetica-Bold", 9)
            # Uno muy largo se corta: es solo para reconocer la hoja.
            renglones = simpleSplit(
                self._titulo, "Helvetica-Bold", 9, ANCHO - 2 * MARGEN_X - 12
            )
            texto = renglones[0] + ("…" if len(renglones) > 1 else "")
            self.drawString(MARGEN_X, ALTO - 3.35 * cm, texto)
        if self._marca_texto:
            self.saveState()
            self.translate(ANCHO / 2, ALTO / 2)
            self.rotate(45)
            color = ROJO_MARCA if self._es_cancelado else AZUL
            self.setFillColor(color, alpha=0.14)
            tamano = 56 if self._es_cancelado else 40
            self.setFont("Helvetica-Bold", tamano)
            for idx, renglon in enumerate(self._marca_texto.split("\n")):
                self.drawCentredString(0, -idx * 1.9 * cm, renglon)
            self.restoreState()
        self.restoreState()


class _CajaValidacionOficio(KeepTogether):
    """Tarjeta compacta de validación documental con QR y código."""


def _construir_caja_qr(oficio: Oficio, ancho: float, *, muestra: bool) -> Table:
    codigo_txt = oficio.codigo_visible if oficio.codigo else "XXXX-XXXX-XXXX"
    enlace = _url_verificacion_oficio(oficio)
    qr_img = imagen_qr(enlace)
    buf = io.BytesIO()
    qr_img.save(buf, format="PNG")
    buf.seek(0)
    qr_flow = ImagenPdf(buf, 2.0 * cm, 2.0 * cm)

    rotulo = ParagraphStyle(
        "of_qr_rot",
        fontName="Helvetica-Bold",
        fontSize=7.5,
        leading=9.5,
        textColor=AZUL,
    )
    aviso = ParagraphStyle(
        "of_qr_aviso", fontName="Helvetica", fontSize=7.2, leading=9.5, textColor=GRIS
    )
    codigo_st = ParagraphStyle(
        "of_qr_cod",
        fontName="Courier-Bold",
        fontSize=10,
        leading=12,
        textColor=AZUL,
    )
    nota_muestra = " (muestra sin validez)" if muestra or not oficio.codigo else ""
    detalle = [
        Paragraph("VALIDACIÓN DOCUMENTAL", rotulo),
        Paragraph(
            "Escanee el código QR o escriba el código en el portal para comprobar "
            "que este oficio fue emitido por la Facultad y no ha sido alterado.",
            aviso,
        ),
        Spacer(1, 2),
        Paragraph(
            f"<b>Código:</b> {escape(codigo_txt)}{escape(nota_muestra)}",
            codigo_st,
        ),
        Paragraph(
            f"Portal: {escape(settings.VERIFY_BASE_URL)}",
            aviso,
        ),
    ]
    tabla = Table(
        [[qr_flow, detalle]],
        colWidths=[2.5 * cm, ancho - 2.5 * cm],
        hAlign="LEFT",
    )
    tabla.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, LINEA),
                ("LINEBEFORE", (0, 0), (0, -1), 2.4, AZUL),
                ("BACKGROUND", (0, 0), (-1, -1), BLANCO),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (0, -1), 8),
                ("RIGHTPADDING", (0, 0), (0, -1), 4),
                ("LEFTPADDING", (1, 0), (1, -1), 6),
                ("RIGHTPADDING", (1, 0), (1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tabla


def _estilos_oficio() -> dict[str, ParagraphStyle]:
    base = {
        "fontName": "Helvetica",
        "fontSize": 10.2,
        "leading": 14.5,
        "textColor": TINTA,
    }
    return {
        "fecha": ParagraphStyle(
            "of_fecha", **{**base, "fontSize": 9.8}, alignment=TA_RIGHT
        ),
        "folio": ParagraphStyle(
            "of_folio",
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=13.5,
            textColor=AZUL,
            alignment=TA_RIGHT,
        ),
        "asunto": ParagraphStyle(
            "of_asunto",
            fontName="Helvetica",
            fontSize=9.8,
            leading=13.2,
            textColor=TINTA,
            alignment=TA_RIGHT,
        ),
        "dest": ParagraphStyle(
            "of_dest",
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=13.5,
            textColor=TINTA,
        ),
        "dest_sub": ParagraphStyle(
            "of_dest_sub",
            fontName="Helvetica",
            fontSize=10.0,
            leading=13.0,
            textColor=TINTA,
        ),
        "subtitulo": ParagraphStyle(
            "of_sub",
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14.0,
            textColor=AZUL,
            spaceBefore=6,
            spaceAfter=4,
            keepWithNext=True,
        ),
        "lista": ParagraphStyle(
            "of_lista",
            **base,
            alignment=TA_JUSTIFY,
            leftIndent=16,
            firstLineIndent=-10,
            spaceAfter=3,
        ),
        "celda": ParagraphStyle(
            "of_celda",
            fontName="Helvetica",
            fontSize=9.0,
            leading=11.8,
            textColor=TINTA,
        ),
        "celda_enc": ParagraphStyle(
            "of_celda_enc",
            fontName="Helvetica-Bold",
            fontSize=9.0,
            leading=11.8,
            textColor=AZUL,
        ),
        "lema": ParagraphStyle(
            "of_lema",
            fontName="Times-Italic",
            fontSize=11.5,
            leading=14.5,
            textColor=TINTA,
            alignment=TA_CENTER,
        ),
        "firma_enc": ParagraphStyle(
            "of_firma_enc",
            fontName="Helvetica-Bold",
            fontSize=8.0,
            leading=10.5,
            textColor=GRIS,
            alignment=TA_CENTER,
        ),
        "firma_linea": ParagraphStyle(
            "of_firma_linea",
            fontName="Helvetica",
            fontSize=8.5,
            leading=10.0,
            textColor=GRIS,
            alignment=TA_CENTER,
        ),
        "firma_nom": ParagraphStyle(
            "of_firma_nom",
            fontName="Helvetica-Bold",
            fontSize=9.5,
            leading=12.0,
            textColor=TINTA,
            alignment=TA_CENTER,
        ),
        "firma_cargo": ParagraphStyle(
            "of_firma_cargo",
            fontName="Helvetica",
            fontSize=8.5,
            leading=11.0,
            textColor=GRIS,
            alignment=TA_CENTER,
        ),
        "ccp": ParagraphStyle(
            "of_ccp",
            fontName="Helvetica",
            fontSize=7.8,
            leading=10.2,
            textColor=GRIS,
        ),
        "alerta_cancel": ParagraphStyle(
            "of_cancel",
            fontName="Helvetica-Bold",
            fontSize=9.0,
            leading=12.0,
            textColor=ROJO_MARCA,
            spaceAfter=6,
        ),
    }


def _obtener_attr(obj, clave: str, defecto=""):
    if isinstance(obj, dict):
        return obj.get(clave, defecto)
    return getattr(obj, clave, defecto)


def _resolver_lista_firmantes(oficio: Oficio, firmantes_override=None) -> list:
    if firmantes_override is not None:
        return list(firmantes_override)
    if oficio.pk:
        existentes = list(oficio.firmantes.select_related("puesto").all())
        if existentes:
            return existentes
    if oficio.firmante_nombre or oficio.firmante_cargo:
        return [
            {
                "encabezado": "",
                "nombre": oficio.firmante_nombre or oficio.firmante_cargo,
                "cargo": oficio.firmante_cargo if oficio.firmante_nombre else "",
                "puesto": oficio.firmante,
                "usar_firma_digital": False,
                "firma_imagen": None,
            }
        ]
    return []


def _resolver_bytes_firma(firmante, firma_resolver=None) -> bytes | None:
    if not _obtener_attr(firmante, "usar_firma_digital", False):
        return None
    guardada = _obtener_attr(firmante, "firma_imagen", None)
    if guardada:
        return bytes(guardada)
    if firma_resolver is not None:
        return firma_resolver(firmante)
    puesto = _obtener_attr(firmante, "puesto", None)
    puesto_id = puesto.pk if hasattr(puesto, "pk") else puesto
    if not puesto_id:
        return None
    dato = (
        FirmaPuesto.objects.filter(puesto_id=puesto_id)
        .values_list("imagen", flat=True)
        .first()
    )
    return bytes(dato) if dato else None


def _celda_firmante(firmante, estilos: dict, firma_resolver=None) -> list:
    piezas: list = []
    encabezado = str(_obtener_attr(firmante, "encabezado", "") or "").strip()
    if encabezado:
        piezas.append(
            Paragraph(
                escape(formato.normalizar_texto_pdf(encabezado.upper())),
                estilos["firma_enc"],
            )
        )
    else:
        piezas.append(Spacer(1, 10.5))

    raw_img = _resolver_bytes_firma(firmante, firma_resolver)
    compuesta = _imagen_firma_rgb(raw_img) if raw_img else None
    if compuesta:
        buf, w_pt, h_pt = compuesta
        img = ImagenPdf(buf, w_pt, h_pt)
        img.hAlign = "CENTER"
        piezas.append(Spacer(1, max(0, FIRMA_MAX_ALTO - h_pt) / 2 + 2))
        piezas.append(img)
        piezas.append(Spacer(1, 2))
    else:
        piezas.append(Spacer(1, 1.45 * cm))

    piezas.append(
        Paragraph("___________________________________", estilos["firma_linea"])
    )
    nombre = str(_obtener_attr(firmante, "nombre", "") or "").strip()
    cargo = str(_obtener_attr(firmante, "cargo", "") or "").strip()
    if nombre:
        piezas.append(
            Paragraph(
                escape(formato.normalizar_texto_pdf(nombre)),
                estilos["firma_nom"],
            )
        )
    if cargo:
        piezas.append(
            Paragraph(
                escape(formato.normalizar_texto_pdf(cargo)),
                estilos["firma_cargo"],
            )
        )
    return piezas


def _bloques_a_flowables(cuerpo: str, estilos: dict, ancho: float) -> list:
    elementos: list = []
    for idx, bloque in enumerate(formato.parsear_bloques(cuerpo)):
        if bloque.tipo == "salto":
            elementos.append(PageBreak())
        elif bloque.tipo == "regla":
            elementos.append(
                HRFlowable(
                    width="100%",
                    thickness=0.6,
                    color=LINEA,
                    spaceBefore=6,
                    spaceAfter=8,
                )
            )
        elif bloque.tipo == "subtitulo":
            elementos.append(
                Paragraph(formato.runs_a_reportlab(bloque.runs), estilos["subtitulo"])
            )
        elif bloque.tipo == "lista":
            for n, item_runs in enumerate(bloque.items, start=1):
                marcador = f"{n}." if bloque.ordenada else "\u2022"
                html = f"{marcador}  {formato.runs_a_reportlab(item_runs)}"
                elementos.append(Paragraph(html, estilos["lista"]))
            elementos.append(Spacer(1, 5))
        elif bloque.tipo == "tabla":
            if not bloque.filas:
                continue
            num_cols = len(bloque.filas[0])
            col_w = ancho / num_cols
            data = []
            for r_idx, fila in enumerate(bloque.filas):
                est = (
                    estilos["celda_enc"]
                    if bloque.con_encabezado and r_idx == 0
                    else estilos["celda"]
                )
                data.append([Paragraph(formato.runs_a_reportlab(c), est) for c in fila])
            tabla = Table(
                data,
                colWidths=[col_w] * num_cols,
                repeatRows=1 if bloque.con_encabezado else 0,
                hAlign="LEFT",
            )
            estilo_tbl = [
                ("GRID", (0, 0), (-1, -1), 0.5, LINEA),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
            if bloque.con_encabezado:
                estilo_tbl.append(("BACKGROUND", (0, 0), (-1, 0), FONDO_ENCABEZADO))
            tabla.setStyle(TableStyle(estilo_tbl))
            elementos.append(Spacer(1, 3))
            elementos.append(tabla)
            elementos.append(Spacer(1, 8))
        else:
            alineacion = ALINEACIONES.get(bloque.alineacion, TA_JUSTIFY)
            sangria = (
                1.0 * cm
                if bloque.sangria and bloque.alineacion in ("justify", "left")
                else 0
            )
            st = ParagraphStyle(
                f"of_p_{idx}",
                fontName="Helvetica",
                fontSize=10.2,
                leading=14.5,
                textColor=TINTA,
                alignment=alineacion,
                firstLineIndent=sangria,
                spaceAfter=7,
            )
            html = "<br/>".join(formato.runs_a_reportlab(ln) for ln in bloque.lineas)
            elementos.append(Paragraph(html, st))
    return elementos


def oficio_en_pdf(
    oficio: Oficio,
    *,
    muestra: bool = False,
    firmantes_override=None,
    firma_resolver=None,
) -> bytes:
    """Construye el PDF oficial membretado de un oficio con formato rico."""
    buf = io.BytesIO()
    ancho = ANCHO - 2 * MARGEN_X
    estilos = _estilos_oficio()

    es_cancelado = oficio.estado == Oficio.Estado.CANCELADO
    if es_cancelado:
        marca = "CANCELADO"
    elif muestra or oficio.estado == Oficio.Estado.BORRADOR:
        marca = "BORRADOR\nVISTA PREVIA"
    else:
        marca = ""

    def crear_lienzo(*args, **kwargs):
        return _LienzoOficio(
            *args,
            marca_texto=marca,
            es_cancelado=es_cancelado,
            **kwargs,
        )

    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=MARGEN_X,
        rightMargin=MARGEN_X,
        topMargin=TOPE_CUERPO_CM * cm,
        bottomMargin=3.1 * cm,
        title=f"Oficio {oficio.folio or 'Borrador'}",
        author=settings.DEPENDENCIA,
    )

    lugar = (oficio.lugar or settings.CIUDAD).strip()
    folio_texto = (
        f"Oficio No. {oficio.folio}" if oficio.folio else "BORRADOR — SIN FOLIO"
    )
    historia: list = [
        Paragraph(
            escape(
                formato.normalizar_texto_pdf(f"{lugar}, a {fecha_larga(oficio.fecha)}.")
            ),
            estilos["fecha"],
        ),
        Paragraph(escape(formato.normalizar_texto_pdf(folio_texto)), estilos["folio"]),
        Paragraph(
            f"<b>Asunto:</b> {escape(formato.normalizar_texto_pdf(oficio.asunto))}",
            estilos["asunto"],
        ),
        HRFlowable(
            width="100%",
            thickness=0.9,
            color=ORO,
            spaceBefore=5,
            spaceAfter=10,
        ),
    ]

    if es_cancelado and oficio.motivo_cancelacion:
        motivo_txt = escape(formato.normalizar_texto_pdf(oficio.motivo_cancelacion))
        historia.append(
            Paragraph(
                f"CANCELADO — {motivo_txt}",
                estilos["alerta_cancel"],
            )
        )

    if oficio.destinatario:
        historia.append(
            Paragraph(
                escape(formato.normalizar_texto_pdf(oficio.destinatario)),
                estilos["dest"],
            )
        )
    if oficio.cargo_destinatario:
        historia.append(
            Paragraph(
                escape(formato.normalizar_texto_pdf(oficio.cargo_destinatario)),
                estilos["dest_sub"],
            )
        )
    if oficio.dependencia:
        historia.append(
            Paragraph(
                escape(formato.normalizar_texto_pdf(oficio.dependencia)),
                estilos["dest_sub"],
            )
        )
    historia.append(Paragraph("PRESENTE.", estilos["dest"]))
    historia.append(Spacer(1, 10))

    cuerpo_flow = _bloques_a_flowables(
        oficio.cuerpo or "(Sin texto registrado)", estilos, ancho
    )
    historia.extend(cuerpo_flow)

    # Cierre y firmantes
    encabezado_cierre: list = [
        Spacer(1, 10),
        _Rotulo("ATENTAMENTE", "Helvetica-Bold", 9.5, TINTA, 2.0, "center"),
    ]
    if oficio.incluir_lema and settings.LEMA:
        encabezado_cierre.append(
            Paragraph(
                f"\u00ab{escape(formato.normalizar_texto_pdf(settings.LEMA))}\u00bb",
                estilos["lema"],
            )
        )
    encabezado_cierre.append(Spacer(1, 8))

    firmantes = _resolver_lista_firmantes(oficio, firmantes_override)
    if not firmantes:
        historia.append(
            KeepTogether(
                encabezado_cierre
                + [
                    Spacer(1, 1.45 * cm),
                    Paragraph(
                        "___________________________________", estilos["firma_linea"]
                    ),
                ]
            )
        )
    elif len(firmantes) == 1:
        historia.append(
            KeepTogether(
                encabezado_cierre
                + _celda_firmante(firmantes[0], estilos, firma_resolver)
            )
        )
    else:
        mitad = ancho / 2
        celdas_estilo = TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
        pares = len(firmantes) // 2
        for i in range(pares):
            izq = _celda_firmante(firmantes[i * 2], estilos, firma_resolver)
            der = _celda_firmante(firmantes[i * 2 + 1], estilos, firma_resolver)
            fila_tbl = Table([[izq, der]], colWidths=[mitad, mitad], hAlign="CENTER")
            fila_tbl.setStyle(celdas_estilo)
            bloque = (
                encabezado_cierre + [fila_tbl] if i == 0 else [Spacer(1, 6), fila_tbl]
            )
            historia.append(KeepTogether(bloque))
        if len(firmantes) % 2 == 1:
            ultimo = _celda_firmante(firmantes[-1], estilos, firma_resolver)
            historia.append(KeepTogether([Spacer(1, 6)] + ultimo))

    if oficio.con_copia:
        lineas_ccp = "<br/>".join(
            escape(formato.normalizar_texto_pdf(ln.strip()))
            for ln in oficio.con_copia.splitlines()
            if ln.strip()
        )
        if lineas_ccp:
            historia.append(Spacer(1, 14))
            historia.append(Paragraph(f"<b>c.c.p.</b> {lineas_ccp}", estilos["ccp"]))

    if oficio.con_validacion:
        historia.append(Spacer(1, 12))
        historia.append(
            _CajaValidacionOficio([_construir_caja_qr(oficio, ancho, muestra=muestra)])
        )

    doc.build(historia, canvasmaker=crear_lienzo)
    return buf.getvalue()


def _tabla_de_acuerdos(acuerdos: list[Acuerdo]) -> list:
    """Sin su avance: la hoja firmada dice siempre lo mismo."""
    if not acuerdos:
        return []
    filas = [
        [Paragraph(x, ETIQUETA) for x in ("Acuerdo", "Responsable", "Límite")],
        *(
            [
                Paragraph(escape(ac.descripcion), TEXTO),
                Paragraph(escape(_responsable(ac)), TEXTO),
                Paragraph(
                    f"{ac.fecha_limite:%d/%m/%Y}" if ac.fecha_limite else "-", TEXTO
                ),
            ]
            for ac in acuerdos
        ),
    ]
    return [tabla_de_renglones(filas, [None, 4.5 * cm, 2.5 * cm]), Spacer(1, 6)]


def _responsable(ac: Acuerdo) -> str:
    if ac.responsable_nombre or not ac.responsable:
        return ac.responsable_nombre or "-"
    return ac.responsable.get_full_name() or ac.responsable.username


def minuta_en_pdf(minuta: Minuta) -> bytes:
    """Construye el PDF oficial de una minuta o, antes de la junta, su convocatoria."""
    convocada = minuta.estado == Minuta.Estado.CONVOCADA
    nombre = "Convocatoria" if convocada else "Minuta"
    horario = ""
    if minuta.hora_inicio:
        horario = minuta.hora_inicio.strftime("%H:%M")
        if minuta.hora_fin:
            horario += f" a {minuta.hora_fin.strftime('%H:%M')}"

    contenido = [
        Paragraph(f"{nombre} {escape(minuta.folio)}", TITULO),
        Paragraph(escape(minuta.titulo), SUBTITULO),
        Spacer(1, 8),
        tabla_de_renglones(
            [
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
                    Paragraph("Convocó", ETIQUETA),
                    Paragraph(escape(minuta.convoco or "-"), TEXTO),
                ],
                *(
                    [Paragraph(etiqueta, ETIQUETA), Paragraph(escape(texto), TEXTO)]
                    for etiqueta, texto in (
                        ("Asunto", minuta.asunto),
                        ("Continuación de", str(minuta.continua_de or "")),
                    )
                    if texto
                ),
            ],
            [4.5 * cm, None],
        ),
        Spacer(1, 10),
    ]

    gente = list(minuta.asistentes.all())
    presentes = [a.nombre for a in gente if convocada or a.fue]
    faltaron = [a.nombre for a in gente if not (convocada or a.fue)]
    for titulo, nombres in (
        ("Convocados" if convocada else "Asistentes", presentes),
        ("No asistieron", faltaron),
    ):
        if nombres:
            contenido.append(Paragraph(titulo, SUBTITULO))
            contenido += _parrafos("\n".join(nombres))

    acuerdos = list(minuta.acuerdos.select_related("responsable").order_by("id"))
    puntos = list(minuta.puntos.all())
    if puntos:
        contenido.append(Paragraph("Orden del día", SUBTITULO))
    for numero, punto in enumerate(puntos, start=1):
        contenido += _parrafos(f"{numero}. {punto.titulo}")
        contenido += _parrafos(punto.desarrollo)
        contenido += _tabla_de_acuerdos([a for a in acuerdos if a.punto_id == punto.pk])

    if minuta.comentarios:
        contenido.append(Paragraph("Comentarios", SUBTITULO))
        contenido += _parrafos(minuta.comentarios)

    if minuta.resumen:
        contenido.append(Paragraph("Notas de la junta", SUBTITULO))
        contenido += _parrafos(minuta.resumen)

    if sueltos := [a for a in acuerdos if a.punto_id is None]:
        contenido.append(Paragraph("Acuerdos", SUBTITULO))
        contenido += _tabla_de_acuerdos(sueltos)

    if not convocada:
        contenido += [Spacer(1, 22), Paragraph("Firmas de conformidad", SUBTITULO)]
        for quien in presentes or [""]:
            contenido.append(Spacer(1, 14))
            contenido.append(
                Paragraph(f"______________________________  {escape(quien)}", TEXTO)
            )

    titulo = f"{nombre} {minuta.folio}"
    salida = io.BytesIO()
    SimpleDocTemplate(
        salida,
        pagesize=letter,
        leftMargin=MARGEN_X,
        rightMargin=MARGEN_X,
        topMargin=3.6 * cm,
        bottomMargin=3.1 * cm,
        title=titulo,
    ).build(
        contenido,
        canvasmaker=partial(_LienzoOficio, titulo=f"{titulo} · {minuta.titulo}"),
    )
    return salida.getvalue()
