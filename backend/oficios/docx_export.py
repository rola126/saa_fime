"""Exportación nativa OOXML (.docx) de oficios sin dependencias externas."""

import io
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import quoteattr

from django.conf import settings
from PIL import Image

from constancias.pdf import fecha_larga, imagen_qr

from . import formato
from .models import FirmaPuesto, Oficio

NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
NS_XML = "http://www.w3.org/XML/1998/namespace"
NS_REL_IMG = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
NS_REL_HDR = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/header"
)
NS_REL_FTR = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer"
)
NS_REL_STY = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles"
)
NS_REL_NUM = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering"
)
NS_REL_DOC = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
)

ET.register_namespace("w", NS_W)
ET.register_namespace("r", NS_R)
ET.register_namespace("wp", NS_WP)
ET.register_namespace("a", NS_A)
ET.register_namespace("pic", NS_PIC)

AZUL_HEX = "3251AC"
ORO_HEX = "BF9B4C"
GRIS_HEX = "5B6372"
TINTA_HEX = "1C2233"
LINEA_HEX = "D9DEE8"
ENC_BG_HEX = "F0F4FA"

EMU_POR_CM = 360000
TWIPS_POR_CM = 567
ANCHO_CUERPO_TWIPS = 12240 - 2 * (3 * TWIPS_POR_CM)  # ~8838 twips


def _tag(ns: str, nombre: str) -> str:
    return f"{{{ns}}}{nombre}"


def _w(nombre: str, attrs: dict | None = None, texto: str | None = None) -> ET.Element:
    el = ET.Element(_tag(NS_W, nombre))
    for k, v in (attrs or {}).items():
        if ":" in k:
            pref, loc = k.split(":", 1)
            ns_map = {"w": NS_W, "r": NS_R, "xml": NS_XML}
            el.set(_tag(ns_map[pref], loc), str(v))
        else:
            el.set(_tag(NS_W, k), str(v))
    if texto is not None:
        el.text = texto
    return el


def _xml_bytes(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _rels_xml(relaciones: list[tuple[str, str, str]]) -> bytes:
    lineas = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
    ]
    for r_id, tipo, destino in relaciones:
        lineas.append(
            f"<Relationship Id={quoteattr(r_id)} "
            f"Type={quoteattr(tipo)} Target={quoteattr(destino)}/>"
        )
    lineas.append("</Relationships>")
    return "\n".join(lineas).encode("utf-8")


def _content_types_xml() -> bytes:
    return (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        b'  <Default Extension="rels" '
        b'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        b'  <Default Extension="xml" ContentType="application/xml"/>\n'
        b'  <Default Extension="png" ContentType="image/png"/>\n'
        b'  <Override PartName="/word/document.xml" ContentType='
        b'"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>\n'
        b'  <Override PartName="/word/styles.xml" ContentType='
        b'"application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>\n'
        b'  <Override PartName="/word/numbering.xml" ContentType='
        b'"application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>\n'
        b'  <Override PartName="/word/header1.xml" ContentType='
        b'"application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>\n'
        b'  <Override PartName="/word/footer1.xml" ContentType='
        b'"application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>\n'
        b"</Types>\n"
    )


def _cargar_imagen_png(ruta: str, max_w_cm: float, max_h_cm: float):
    if not ruta:
        return None
    p = Path(ruta)
    if not p.is_file():
        return None
    try:
        with Image.open(p) as original:
            rgba = original.convert("RGBA")
            w_px, h_px = rgba.size
            if w_px <= 0 or h_px <= 0:
                return None
            buf = io.BytesIO()
            rgba.save(buf, "PNG")
            datos = buf.getvalue()
    except (OSError, ValueError):
        return None
    escala = min(max_w_cm / w_px, max_h_cm / h_px)
    return datos, int(w_px * escala * EMU_POR_CM), int(h_px * escala * EMU_POR_CM)


def _preparar_firma_png(raw: bytes, max_w_cm: float, max_h_cm: float):
    try:
        with Image.open(io.BytesIO(raw)) as original:
            rgba = original.convert("RGBA")
            w_px, h_px = rgba.size
            if w_px <= 0 or h_px <= 0:
                return None
            buf = io.BytesIO()
            rgba.save(buf, "PNG")
            datos = buf.getvalue()
    except (OSError, ValueError):
        return None
    escala = min(max_w_cm / w_px, max_h_cm / h_px)
    return datos, int(w_px * escala * EMU_POR_CM), int(h_px * escala * EMU_POR_CM)


def _crear_drawing(r_id: str, doc_pr_id: int, nombre: str, cx: int, cy: int):
    run = _w("r")
    drawing = _w("drawing")
    inline = ET.SubElement(
        drawing,
        _tag(NS_WP, "inline"),
        {"distT": "0", "distB": "0", "distL": "0", "distR": "0"},
    )
    ET.SubElement(inline, _tag(NS_WP, "extent"), {"cx": str(cx), "cy": str(cy)})
    ET.SubElement(inline, _tag(NS_WP, "docPr"), {"id": str(doc_pr_id), "name": nombre})
    graphic = ET.SubElement(inline, _tag(NS_A, "graphic"))
    gd = ET.SubElement(
        graphic,
        _tag(NS_A, "graphicData"),
        {"uri": "http://schemas.openxmlformats.org/drawingml/2006/picture"},
    )
    pic = ET.SubElement(gd, _tag(NS_PIC, "pic"))
    nv = ET.SubElement(pic, _tag(NS_PIC, "nvPicPr"))
    ET.SubElement(nv, _tag(NS_PIC, "cNvPr"), {"id": str(doc_pr_id), "name": nombre})
    ET.SubElement(nv, _tag(NS_PIC, "cNvPicPr"))
    blip_fill = ET.SubElement(pic, _tag(NS_PIC, "blipFill"))
    ET.SubElement(blip_fill, _tag(NS_A, "blip"), {_tag(NS_R, "embed"): r_id})
    stretch = ET.SubElement(blip_fill, _tag(NS_A, "stretch"))
    ET.SubElement(stretch, _tag(NS_A, "fillRect"))
    sp = ET.SubElement(pic, _tag(NS_PIC, "spPr"))
    xfrm = ET.SubElement(sp, _tag(NS_A, "xfrm"))
    ET.SubElement(xfrm, _tag(NS_A, "off"), {"x": "0", "y": "0"})
    ET.SubElement(xfrm, _tag(NS_A, "ext"), {"cx": str(cx), "cy": str(cy)})
    prst = ET.SubElement(sp, _tag(NS_A, "prstGeom"), {"prst": "rect"})
    ET.SubElement(prst, _tag(NS_A, "avLst"))
    run.append(drawing)
    return run


def _crear_run(
    texto: str,
    *,
    negrita: bool = False,
    cursiva: bool = False,
    subrayado: bool = False,
    color: str = TINTA_HEX,
    sz_pt: float = 10.5,
    fuente: str = "Calibri",
) -> ET.Element:
    r = _w("r")
    rpr = _w("rPr")
    rpr.append(
        _w(
            "rFonts",
            {
                "ascii": fuente,
                "hAnsi": fuente,
                "cs": fuente,
            },
        )
    )
    if negrita:
        rpr.append(_w("b"))
    if cursiva:
        rpr.append(_w("i"))
    rpr.append(_w("color", {"val": color}))
    sz = str(int(round(sz_pt * 2)))
    rpr.append(_w("sz", {"val": sz}))
    rpr.append(_w("szCs", {"val": sz}))
    if subrayado:
        rpr.append(_w("u", {"val": "single"}))
    r.append(rpr)
    r.append(_w("t", {"xml:space": "preserve"}, texto))
    return r


def _crear_parrafo(
    runs: list[ET.Element] | None = None,
    *,
    jc: str = "left",
    before: int = 0,
    after: int = 80,
    line: int = 276,
    first_line: int = 0,
    num_id: int | None = None,
    borde_inferior: tuple[str, int] | None = None,
) -> ET.Element:
    p = _w("p")
    ppr = _w("pPr")
    if num_id is not None:
        num = _w("numPr")
        num.append(_w("ilvl", {"val": "0"}))
        num.append(_w("numId", {"val": str(num_id)}))
        ppr.append(num)
    if borde_inferior:
        color, sz = borde_inferior
        pbdr = _w("pBdr")
        pbdr.append(
            _w("bottom", {"val": "single", "sz": str(sz), "space": "2", "color": color})
        )
        ppr.append(pbdr)
    ppr.append(
        _w(
            "spacing",
            {
                "before": str(before),
                "after": str(after),
                "line": str(line),
                "lineRule": "auto",
            },
        )
    )
    if first_line:
        ppr.append(_w("ind", {"firstLine": str(first_line)}))
    jc_map = {"justify": "both", "center": "center", "right": "right", "left": "left"}
    ppr.append(_w("jc", {"val": jc_map.get(jc, "left")}))
    p.append(ppr)
    for r in runs or []:
        p.append(r)
    return p


def _tabla_sin_bordes(col_widths: list[int]) -> ET.Element:
    tbl = _w("tbl")
    pr = _w("tblPr")
    pr.append(_w("tblW", {"w": str(sum(col_widths)), "type": "dxa"}))
    borders = _w("tblBorders")
    for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
        borders.append(
            _w(lado, {"val": "none", "sz": "0", "space": "0", "color": "auto"})
        )
    pr.append(borders)
    tbl.append(pr)
    grid = _w("tblGrid")
    for cw in col_widths:
        grid.append(_w("gridCol", {"w": str(cw)}))
    tbl.append(grid)
    return tbl


def _styles_xml() -> bytes:
    raiz = _w("styles")
    doc_def = _w("docDefaults")
    rpr_def = _w("rPrDefault")
    rpr = _w("rPr")
    rpr.append(_w("rFonts", {"ascii": "Calibri", "hAnsi": "Calibri", "cs": "Calibri"}))
    rpr.append(_w("sz", {"val": "21"}))
    rpr.append(_w("szCs", {"val": "21"}))
    rpr_def.append(rpr)
    doc_def.append(rpr_def)
    raiz.append(doc_def)
    st = _w("style", {"type": "paragraph", "default": "1", "styleId": "Normal"})
    st.append(_w("name", {"val": "Normal"}))
    raiz.append(st)
    return _xml_bytes(raiz)


def _numbering_xml() -> bytes:
    raiz = _w("numbering")
    # abstractNumId 0 = viñetas, abstractNumId 1 = numerada
    for aid, fmt, lvl_txt in ((0, "bullet", "•"), (1, "decimal", "%1.")):
        ab = _w("abstractNum", {"abstractNumId": str(aid)})
        lvl = _w("lvl", {"ilvl": "0"})
        lvl.append(_w("start", {"val": "1"}))
        lvl.append(_w("numFmt", {"val": fmt}))
        lvl.append(_w("lvlText", {"val": lvl_txt}))
        lvl.append(_w("lvlJc", {"val": "left"}))
        ppr = _w("pPr")
        ppr.append(_w("ind", {"left": "420", "hanging": "220"}))
        lvl.append(ppr)
        ab.append(lvl)
        raiz.append(ab)
    for nid, aid in ((1, 0), (2, 1)):
        num = _w("num", {"numId": str(nid)})
        num.append(_w("abstractNumId", {"val": str(aid)}))
        raiz.append(num)
    return _xml_bytes(raiz)


def _obtener_attr(obj, clave: str, defecto=""):
    if isinstance(obj, dict):
        return obj.get(clave, defecto)
    return getattr(obj, clave, defecto)


def _resolver_firmantes(oficio: Oficio, firmantes_override=None) -> list:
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


def oficio_en_docx(
    oficio: Oficio,
    *,
    firmantes_override=None,
    firma_resolver=None,
) -> bytes:
    """Construye un archivo Word ``.docx`` editable con membrete oficial FIME."""
    doc_pr = 0

    def siguiente_id() -> int:
        nonlocal doc_pr
        doc_pr += 1
        return doc_pr

    media: dict[str, bytes] = {}
    doc_rels: list[tuple[str, str, str]] = [
        ("rId1", NS_REL_STY, "styles.xml"),
        ("rId2", NS_REL_NUM, "numbering.xml"),
        ("rId3", NS_REL_HDR, "header1.xml"),
        ("rId4", NS_REL_FTR, "footer1.xml"),
    ]
    next_doc_rid = 5
    hdr_rels: list[tuple[str, str, str]] = []

    def agregar_media_doc(nombre: str, datos: bytes) -> str:
        nonlocal next_doc_rid
        r_id = f"rId{next_doc_rid}"
        next_doc_rid += 1
        media[f"word/media/{nombre}"] = datos
        doc_rels.append((r_id, NS_REL_IMG, f"media/{nombre}"))
        return r_id

    # --- Header ---
    hdr = _w("hdr")
    hdr_tbl = _tabla_sin_bordes([4800, 4800])
    hdr_tr = _w("tr")
    c_izq = _w("tc")
    c_izq_pr = _w("tcPr")
    c_izq_pr.append(_w("tcW", {"w": "4800", "type": "dxa"}))
    c_izq_pr.append(_w("vAlign", {"val": "center"}))
    c_izq.append(c_izq_pr)
    logo_u = _cargar_imagen_png(settings.LOGO_PATH, 4.8, 2.2)
    if logo_u:
        datos, cx, cy = logo_u
        media["word/media/logo_uadec.png"] = datos
        hdr_rels.append(("rIdH1", NS_REL_IMG, "media/logo_uadec.png"))
        c_izq.append(
            _crear_parrafo(
                [_crear_drawing("rIdH1", siguiente_id(), "Logo UAdeC", cx, cy)],
                after=0,
            )
        )
    else:
        c_izq.append(
            _crear_parrafo(
                [
                    _crear_run(
                        settings.INSTITUCION, negrita=True, color=AZUL_HEX, sz_pt=10
                    )
                ],
                after=0,
            )
        )
    c_der = _w("tc")
    c_der_pr = _w("tcPr")
    c_der_pr.append(_w("tcW", {"w": "4800", "type": "dxa"}))
    c_der_pr.append(_w("vAlign", {"val": "center"}))
    c_der.append(c_der_pr)
    logo_f = _cargar_imagen_png(settings.LOGO_FACULTAD_PATH, 4.4, 2.0)
    if logo_f:
        datos, cx, cy = logo_f
        media["word/media/logo_fime.png"] = datos
        hdr_rels.append(("rIdH2", NS_REL_IMG, "media/logo_fime.png"))
        c_der.append(
            _crear_parrafo(
                [_crear_drawing("rIdH2", siguiente_id(), "Logo FIME", cx, cy)],
                jc="right",
                after=0,
            )
        )
    else:
        c_der.append(
            _crear_parrafo(
                [_crear_run(settings.DEPENDENCIA.upper(), negrita=True, sz_pt=9.5)],
                jc="right",
                after=0,
            )
        )
    hdr_tr.append(c_izq)
    hdr_tr.append(c_der)
    hdr_tbl.append(hdr_tr)
    hdr.append(hdr_tbl)
    hdr.append(
        _crear_parrafo(
            [],
            before=0,
            after=40,
            line=100,
            borde_inferior=(AZUL_HEX, 18),
        )
    )

    # --- Footer ---
    ftr = _w("ftr")
    ftr.append(
        _crear_parrafo([], before=0, after=20, line=80, borde_inferior=(AZUL_HEX, 14))
    )
    ftr.append(
        _crear_parrafo([], before=0, after=40, line=60, borde_inferior=(ORO_HEX, 12))
    )
    for ln in settings.PIE_DIRECCION.split("|"):
        ftr.append(
            _crear_parrafo(
                [_crear_run(ln.strip(), color=TINTA_HEX, sz_pt=8.5)],
                jc="center",
                after=0,
                line=220,
            )
        )

    # --- Document body ---
    documento = _w("document")
    body = _w("body")
    documento.append(body)

    lugar = (oficio.lugar or settings.CIUDAD).strip()
    folio_txt = f"Oficio No. {oficio.folio}" if oficio.folio else "BORRADOR — SIN FOLIO"
    body.append(
        _crear_parrafo(
            [_crear_run(f"{lugar}, a {fecha_larga(oficio.fecha)}.", sz_pt=10)],
            jc="right",
            after=20,
        )
    )
    body.append(
        _crear_parrafo(
            [_crear_run(folio_txt, negrita=True, color=AZUL_HEX, sz_pt=10.5)],
            jc="right",
            after=20,
        )
    )
    body.append(
        _crear_parrafo(
            [
                _crear_run("Asunto: ", negrita=True, sz_pt=10),
                _crear_run(oficio.asunto, sz_pt=10),
            ],
            jc="right",
            after=120,
            borde_inferior=(ORO_HEX, 10),
        )
    )

    if oficio.destinatario:
        body.append(
            _crear_parrafo(
                [_crear_run(oficio.destinatario, negrita=True, sz_pt=10.5)],
                after=0,
                line=240,
            )
        )
    if oficio.cargo_destinatario:
        body.append(
            _crear_parrafo(
                [_crear_run(oficio.cargo_destinatario, sz_pt=10)],
                after=0,
                line=240,
            )
        )
    if oficio.dependencia:
        body.append(
            _crear_parrafo(
                [_crear_run(oficio.dependencia, sz_pt=10)],
                after=0,
                line=240,
            )
        )
    body.append(
        _crear_parrafo(
            [_crear_run("PRESENTE.", negrita=True, sz_pt=10.5)],
            after=160,
        )
    )

    bloques = formato.parsear_bloques(oficio.cuerpo or "(Sin texto registrado)")
    for b in bloques:
        if b.tipo == "salto":
            r = _w("r")
            r.append(_w("br", {"type": "page"}))
            body.append(_crear_parrafo([r], after=0))
        elif b.tipo == "regla":
            body.append(
                _crear_parrafo(
                    [], before=60, after=80, line=100, borde_inferior=(LINEA_HEX, 8)
                )
            )
        elif b.tipo == "subtitulo":
            runs = [
                _crear_run(
                    rn.texto,
                    negrita=True,
                    cursiva=rn.cursiva,
                    subrayado=rn.subrayado,
                    color=AZUL_HEX,
                    sz_pt=11,
                )
                for rn in b.runs
            ]
            body.append(_crear_parrafo(runs, before=120, after=60))
        elif b.tipo == "lista":
            nid = 2 if b.ordenada else 1
            for item_runs in b.items:
                runs = [
                    _crear_run(
                        rn.texto,
                        negrita=rn.negrita,
                        cursiva=rn.cursiva,
                        subrayado=rn.subrayado,
                    )
                    for rn in item_runs
                ]
                body.append(_crear_parrafo(runs, jc="justify", after=40, num_id=nid))
            body.append(_crear_parrafo([], after=40, line=120))
        elif b.tipo == "tabla" and b.filas:
            ncols = len(b.filas[0])
            col_w = ANCHO_CUERPO_TWIPS // ncols
            tbl = _w("tbl")
            tpr = _w("tblPr")
            tpr.append(_w("tblW", {"w": str(col_w * ncols), "type": "dxa"}))
            borders = _w("tblBorders")
            for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
                borders.append(
                    _w(
                        lado,
                        {
                            "val": "single",
                            "sz": "4",
                            "space": "0",
                            "color": LINEA_HEX,
                        },
                    )
                )
            tpr.append(borders)
            tbl.append(tpr)
            grid = _w("tblGrid")
            for _ in range(ncols):
                grid.append(_w("gridCol", {"w": str(col_w)}))
            tbl.append(grid)
            for r_idx, fila in enumerate(b.filas):
                es_enc = b.con_encabezado and r_idx == 0
                tr = _w("tr")
                for celda in fila:
                    tc = _w("tc")
                    tcpr = _w("tcPr")
                    tcpr.append(_w("tcW", {"w": str(col_w), "type": "dxa"}))
                    if es_enc:
                        tcpr.append(
                            _w(
                                "shd",
                                {"val": "clear", "color": "auto", "fill": ENC_BG_HEX},
                            )
                        )
                    tcmar = _w("tcMar")
                    for lado, val in (
                        ("top", "60"),
                        ("bottom", "60"),
                        ("left", "90"),
                        ("right", "90"),
                    ):
                        tcmar.append(_w(lado, {"w": val, "type": "dxa"}))
                    tcpr.append(tcmar)
                    tc.append(tcpr)
                    c_runs = [
                        _crear_run(
                            rn.texto,
                            negrita=es_enc or rn.negrita,
                            cursiva=rn.cursiva,
                            subrayado=rn.subrayado,
                            color=AZUL_HEX if es_enc else TINTA_HEX,
                            sz_pt=9.5,
                        )
                        for rn in celda
                    ]
                    tc.append(_crear_parrafo(c_runs, after=0, line=230))
                    tr.append(tc)
                tbl.append(tr)
            body.append(tbl)
            body.append(_crear_parrafo([], after=80, line=120))
        else:
            runs: list[ET.Element] = []
            for l_idx, ln in enumerate(b.lineas):
                if l_idx > 0:
                    br_r = _w("r")
                    br_r.append(_w("br"))
                    runs.append(br_r)
                for rn in ln:
                    runs.append(
                        _crear_run(
                            rn.texto,
                            negrita=rn.negrita,
                            cursiva=rn.cursiva,
                            subrayado=rn.subrayado,
                        )
                    )
            sangria = 567 if b.sangria and b.alineacion in ("justify", "left") else 0
            body.append(
                _crear_parrafo(
                    runs,
                    jc=b.alineacion,
                    after=120,
                    first_line=sangria,
                )
            )

    # --- ATENTAMENTE + lema ---
    body.append(
        _crear_parrafo(
            [_crear_run("ATENTAMENTE", negrita=True, sz_pt=10)],
            jc="center",
            before=220,
            after=40,
        )
    )
    if oficio.incluir_lema and settings.LEMA:
        body.append(
            _crear_parrafo(
                [
                    _crear_run(
                        f"\u00ab{settings.LEMA}\u00bb",
                        cursiva=True,
                        sz_pt=11,
                        fuente="Times New Roman",
                    )
                ],
                jc="center",
                after=120,
            )
        )

    # --- Firmantes ---
    firmantes = _resolver_firmantes(oficio, firmantes_override)
    mitad = ANCHO_CUERPO_TWIPS // 2
    firma_idx = 0

    def celda_firmante_xml(firmante, ancho_twips: int, span: int = 1) -> ET.Element:
        nonlocal firma_idx
        tc = _w("tc")
        tcpr = _w("tcPr")
        tcpr.append(_w("tcW", {"w": str(ancho_twips), "type": "dxa"}))
        if span > 1:
            tcpr.append(_w("gridSpan", {"val": str(span)}))
        tcpr.append(_w("vAlign", {"val": "bottom"}))
        tc.append(tcpr)

        encabezado = str(_obtener_attr(firmante, "encabezado", "") or "").strip()
        if encabezado:
            tc.append(
                _crear_parrafo(
                    [
                        _crear_run(
                            encabezado.upper(),
                            negrita=True,
                            color=GRIS_HEX,
                            sz_pt=8,
                        )
                    ],
                    jc="center",
                    after=20,
                )
            )
        raw_img = _resolver_bytes_firma(firmante, firma_resolver)
        img_prep = _preparar_firma_png(raw_img, 4.2, 1.5) if raw_img else None
        if img_prep:
            firma_idx += 1
            datos, cx, cy = img_prep
            r_id = agregar_media_doc(f"firma_{firma_idx}.png", datos)
            tc.append(
                _crear_parrafo(
                    [
                        _crear_drawing(
                            r_id, siguiente_id(), f"Firma {firma_idx}", cx, cy
                        )
                    ],
                    jc="center",
                    after=0,
                    line=200,
                )
            )
        else:
            tc.append(_crear_parrafo([], before=420, after=0, line=200))

        tc.append(
            _crear_parrafo(
                [
                    _crear_run(
                        "_______________________________", color=GRIS_HEX, sz_pt=8.5
                    )
                ],
                jc="center",
                after=20,
                line=200,
            )
        )
        nombre = str(_obtener_attr(firmante, "nombre", "") or "").strip()
        cargo = str(_obtener_attr(firmante, "cargo", "") or "").strip()
        if nombre:
            tc.append(
                _crear_parrafo(
                    [_crear_run(nombre, negrita=True, sz_pt=9.5)],
                    jc="center",
                    after=10,
                    line=220,
                )
            )
        if cargo:
            tc.append(
                _crear_parrafo(
                    [_crear_run(cargo, color=GRIS_HEX, sz_pt=8.5)],
                    jc="center",
                    after=40,
                    line=220,
                )
            )
        return tc

    if not firmantes:
        body.append(_crear_parrafo([], before=420, after=0))
        body.append(
            _crear_parrafo(
                [
                    _crear_run(
                        "_______________________________", color=GRIS_HEX, sz_pt=8.5
                    )
                ],
                jc="center",
                after=60,
            )
        )
    else:
        ftbl = _tabla_sin_bordes([mitad, mitad])
        pares = len(firmantes) // 2
        for i in range(pares):
            tr = _w("tr")
            trpr = _w("trPr")
            trpr.append(_w("cantSplit"))
            tr.append(trpr)
            tr.append(celda_firmante_xml(firmantes[i * 2], mitad))
            tr.append(celda_firmante_xml(firmantes[i * 2 + 1], mitad))
            ftbl.append(tr)
        if len(firmantes) % 2 == 1:
            tr = _w("tr")
            trpr = _w("trPr")
            trpr.append(_w("cantSplit"))
            tr.append(trpr)
            tr.append(celda_firmante_xml(firmantes[-1], mitad * 2, span=2))
            ftbl.append(tr)
        body.append(ftbl)

    if oficio.con_copia:
        lineas_ccp = [ln.strip() for ln in oficio.con_copia.splitlines() if ln.strip()]
        if lineas_ccp:
            runs_ccp = [_crear_run("c.c.p. ", negrita=True, color=GRIS_HEX, sz_pt=8)]
            for idx, ln in enumerate(lineas_ccp):
                if idx > 0:
                    br = _w("r")
                    br.append(_w("br"))
                    runs_ccp.append(br)
                runs_ccp.append(_crear_run(ln, color=GRIS_HEX, sz_pt=8))
            body.append(_crear_parrafo(runs_ccp, before=200, after=60, line=210))

    if oficio.con_validacion:
        enlace = (
            f"{settings.VERIFY_BASE_URL.rstrip('/')}/{oficio.codigo or 'SIN-CODIGO'}"
        )
        qr_img = imagen_qr(enlace)
        qbuf = io.BytesIO()
        qr_img.save(qbuf, format="PNG")
        r_qr = agregar_media_doc("qr_verificacion.png", qbuf.getvalue())
        qtbl = _w("tbl")
        qpr = _w("tblPr")
        qpr.append(_w("tblW", {"w": str(ANCHO_CUERPO_TWIPS), "type": "dxa"}))
        qb = _w("tblBorders")
        for lado in ("top", "bottom", "right"):
            qb.append(
                _w(lado, {"val": "single", "sz": "4", "space": "0", "color": LINEA_HEX})
            )
        qb.append(
            _w("left", {"val": "single", "sz": "18", "space": "0", "color": AZUL_HEX})
        )
        qb.append(
            _w("insideV", {"val": "none", "sz": "0", "space": "0", "color": "auto"})
        )
        qb.append(
            _w("insideH", {"val": "none", "sz": "0", "space": "0", "color": "auto"})
        )
        qpr.append(qb)
        qtbl.append(qpr)
        qg = _w("tblGrid")
        qg.append(_w("gridCol", {"w": "1400"}))
        qg.append(_w("gridCol", {"w": str(ANCHO_CUERPO_TWIPS - 1400)}))
        qtbl.append(qg)
        qtr = _w("tr")
        tc_qr = _w("tc")
        tc_qr_pr = _w("tcPr")
        tc_qr_pr.append(_w("tcW", {"w": "1400", "type": "dxa"}))
        tc_qr_pr.append(_w("vAlign", {"val": "center"}))
        tc_qr.append(tc_qr_pr)
        lado_emu = int(1.9 * EMU_POR_CM)
        tc_qr.append(
            _crear_parrafo(
                [
                    _crear_drawing(
                        r_qr, siguiente_id(), "QR Verificacion", lado_emu, lado_emu
                    )
                ],
                jc="center",
                after=0,
            )
        )
        tc_txt = _w("tc")
        tc_txt_pr = _w("tcPr")
        tc_txt_pr.append(
            _w("tcW", {"w": str(ANCHO_CUERPO_TWIPS - 1400), "type": "dxa"})
        )
        tc_txt_pr.append(_w("vAlign", {"val": "center"}))
        tc_txt.append(tc_txt_pr)
        tc_txt.append(
            _crear_parrafo(
                [
                    _crear_run(
                        "VALIDACIÓN DOCUMENTAL", negrita=True, color=AZUL_HEX, sz_pt=8
                    )
                ],
                after=20,
                line=200,
            )
        )
        tc_txt.append(
            _crear_parrafo(
                [
                    _crear_run(
                        "Escanee el código QR o verifique en el portal con el código:",
                        color=GRIS_HEX,
                        sz_pt=7.5,
                    )
                ],
                after=20,
                line=200,
            )
        )
        tc_txt.append(
            _crear_parrafo(
                [
                    _crear_run(
                        oficio.codigo_visible or "XXXX-XXXX-XXXX",
                        negrita=True,
                        color=AZUL_HEX,
                        sz_pt=10,
                        fuente="Courier New",
                    )
                ],
                after=10,
                line=210,
            )
        )
        tc_txt.append(
            _crear_parrafo(
                [_crear_run(settings.VERIFY_BASE_URL, color=GRIS_HEX, sz_pt=7.5)],
                after=0,
                line=190,
            )
        )
        qtr.append(tc_qr)
        qtr.append(tc_txt)
        qtbl.append(qtr)
        body.append(_crear_parrafo([], before=100, after=0, line=100))
        body.append(qtbl)

    # --- Section properties ---
    sect = _w("sectPr")
    sect.append(_w("headerReference", {"type": "default", "r:id": "rId3"}))
    sect.append(_w("footerReference", {"type": "default", "r:id": "rId4"}))
    sect.append(_w("pgSz", {"w": "12240", "h": "15840"}))
    sect.append(
        _w(
            "pgMar",
            {
                "top": "1900",
                "right": str(3 * TWIPS_POR_CM),
                "bottom": "1700",
                "left": str(3 * TWIPS_POR_CM),
                "header": "260",
                "footer": "320",
                "gutter": "0",
            },
        )
    )
    body.append(sect)

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _content_types_xml())
        zf.writestr(
            "_rels/.rels", _rels_xml([("rId1", NS_REL_DOC, "word/document.xml")])
        )
        zf.writestr("word/_rels/document.xml.rels", _rels_xml(doc_rels))
        if hdr_rels:
            zf.writestr("word/_rels/header1.xml.rels", _rels_xml(hdr_rels))
        zf.writestr("word/styles.xml", _styles_xml())
        zf.writestr("word/numbering.xml", _numbering_xml())
        zf.writestr("word/header1.xml", _xml_bytes(hdr))
        zf.writestr("word/footer1.xml", _xml_bytes(ftr))
        zf.writestr("word/document.xml", _xml_bytes(documento))
        for ruta, contenido in media.items():
            zf.writestr(ruta, contenido)
    return out.getvalue()
