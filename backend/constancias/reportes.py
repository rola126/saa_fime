"""Reportes para el administrador: resumen de lo emitido y exportación a Excel.

No hay montos en ningún lado: el sistema solo registra si el documento está
pagado, no pagado, becado o sin costo.
"""

from datetime import date, timedelta
from io import BytesIO

from django.db.models import Count, DateField, Q
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import Documento

_PAGOS = [(valor, etiqueta) for valor, etiqueta in Documento.Pago.choices]
_AZUL = "0B3D6B"


def filtrar(desde=None, hasta=None, tipo=None):
    """Documentos emitidos entre dos fechas (inclusive, hora local) de un tipo."""
    docs = Documento.objects.all()
    if desde:
        docs = docs.filter(fecha__date__gte=desde)
    if hasta:
        docs = docs.filter(fecha__date__lte=hasta)
    if tipo:
        docs = docs.filter(tipo=tipo)
    return docs


def _nombre_persona(usuario: str, nombre: str, apellido: str) -> str:
    """Nombre completo si lo hay; si no, el usuario."""
    return f"{nombre} {apellido}".strip() or usuario


MAX_DIAS_POR_DIA = 92  # periodos más largos se agrupan por mes


def _meses(inicio: date, fin: date):
    """Primer día de cada mes entre ``inicio`` y ``fin``."""
    mes = inicio.replace(day=1)
    while mes <= fin:
        yield mes
        mes = (mes + timedelta(days=32)).replace(day=1)


def serie(docs, desde=None, hasta=None) -> dict:
    """Documentos emitidos a lo largo del tiempo, con ceros donde no hubo.

    Por día si el periodo es de hasta ``MAX_DIAS_POR_DIA`` días; si no, por mes.
    Sin ``desde`` empieza el día del primer documento; sin ``hasta`` termina hoy.
    """
    fin = hasta or timezone.localdate()
    if desde:
        inicio = desde
    else:
        primero = docs.order_by("fecha").values_list("fecha", flat=True).first()
        if primero is None:
            return {"agrupar": "dia", "puntos": []}
        inicio = timezone.localtime(primero).date()
    if inicio > fin:
        return {"agrupar": "dia", "puntos": []}
    por_mes = (fin - inicio).days + 1 > MAX_DIAS_POR_DIA
    corte = (
        TruncMonth("fecha", output_field=DateField()) if por_mes else TruncDate("fecha")
    )
    cuentas = {
        fila["periodo"]: fila["n"]
        for fila in docs.annotate(periodo=corte)
        .order_by()
        .values("periodo")
        .annotate(n=Count("id"))
    }
    if por_mes:
        fechas = list(_meses(inicio, fin))
    else:
        fechas = [inicio + timedelta(days=i) for i in range((fin - inicio).days + 1)]
    return {
        "agrupar": "mes" if por_mes else "dia",
        "puntos": [
            {"fecha": f.isoformat(), "total": cuentas.get(f, 0)} for f in fechas
        ],
    }


def resumen(docs, desde=None, hasta=None) -> dict:
    """Conteos de ``docs``: por pago (solo vigentes), tipo, quien emitió y carrera."""
    cancelados = Count("id", filter=Q(cancelado=True))
    total = docs.count()
    n_cancelados = docs.filter(cancelado=True).count()

    pagos = {
        fila["estado_pago"]: fila["n"]
        for fila in docs.filter(cancelado=False)
        .order_by()
        .values("estado_pago")
        .annotate(n=Count("id"))
    }
    por_pago = [
        {"clave": clave, "nombre": nombre, "total": pagos.get(clave, 0)}
        for clave, nombre in _PAGOS
    ]

    por_tipo = [
        {"nombre": fila["tipo__nombre"], "total": fila["n"], "cancelados": fila["c"]}
        for fila in docs.order_by()
        .values("tipo__nombre")
        .annotate(n=Count("id"), c=cancelados)
        .order_by("-n", "tipo__nombre")
    ]

    por_emisor = [
        {
            "nombre": _nombre_persona(
                fila["emitido_por__username"],
                fila["emitido_por__first_name"],
                fila["emitido_por__last_name"],
            ),
            "total": fila["n"],
            "cancelados": fila["c"],
        }
        for fila in docs.order_by()
        .values(
            "emitido_por__username",
            "emitido_por__first_name",
            "emitido_por__last_name",
        )
        .annotate(n=Count("id"), c=cancelados)
        .order_by("-n", "emitido_por__username")
    ]

    por_carrera = [
        {"nombre": fila["alumno__carrera"] or "—", "total": fila["n"]}
        for fila in docs.filter(cancelado=False)
        .order_by()
        .values("alumno__carrera")
        .annotate(n=Count("id"))
        .order_by("-n", "alumno__carrera")
    ]

    return {
        "total": total,
        "vigentes": total - n_cancelados,
        "cancelados": n_cancelados,
        "por_pago": por_pago,
        "por_tipo": por_tipo,
        "por_emisor": por_emisor,
        "por_carrera": por_carrera,
        "serie": serie(docs, desde, hasta),
    }


def _limpio(valor):
    """Texto apto para una celda: sin caracteres que Excel no admite."""
    if isinstance(valor, str):
        return ILLEGAL_CHARACTERS_RE.sub("", valor)
    return valor


def _agregar(hoja, fila) -> None:
    """Añade una fila; lo que alguien escribió nunca se interpreta como fórmula.

    openpyxl toma como fórmula todo texto que empiece con ``=``; una observación
    como ``=HYPERLINK(...)`` se ejecutaría al abrir el Excel. Se fuerza a texto.
    """
    hoja.append([_limpio(valor) for valor in fila])
    for celda in hoja[hoja.max_row]:
        if celda.data_type == "f":
            celda.data_type = "s"


def _encabezado(hoja, fila: int, titulos) -> None:
    """Escribe una fila de títulos con el estilo del sistema."""
    for columna, titulo in enumerate(titulos, start=1):
        celda = hoja.cell(row=fila, column=columna, value=titulo)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor=_AZUL)
        celda.alignment = Alignment(vertical="center", wrap_text=True)


def _texto_periodo(desde, hasta) -> str:
    """El periodo en palabras: «del 01/12/2026 al 31/12/2026», «desde…», «hasta…»."""
    if desde and hasta:
        return f"del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}"
    if desde:
        return f"desde el {desde:%d/%m/%Y}"
    if hasta:
        return f"hasta el {hasta:%d/%m/%Y}"
    return "todos los documentos"


def _hoja_resumen(hoja, datos: dict, desde, hasta, tipo_nombre: str) -> None:
    """Hoja «Resumen»: periodo y conteos."""
    hoja["A1"] = "Constancias FIME · Reporte de documentos"
    hoja["A1"].font = Font(bold=True, size=14, color=_AZUL)
    hoja["A2"] = f"Periodo: {_texto_periodo(desde, hasta)}"
    hoja["A3"] = f"Tipo: {tipo_nombre or 'todos'}"
    hoja["A4"] = f"Generado: {timezone.localtime():%d/%m/%Y %H:%M}"
    hoja.append([])

    def tabla(titulo, columnas, filas):
        hoja.append([])
        _agregar(hoja, [titulo])
        hoja.cell(row=hoja.max_row, column=1).font = Font(bold=True, size=12)
        _encabezado(hoja, hoja.max_row + 1, columnas)
        for fila in filas:
            _agregar(hoja, fila)

    tabla(
        "Totales",
        ["Concepto", "Documentos"],
        [
            ["Emitidos", datos["total"]],
            ["Vigentes", datos["vigentes"]],
            ["Cancelados", datos["cancelados"]],
        ],
    )
    tabla(
        "Pago (documentos vigentes)",
        ["Estado", "Documentos"],
        [[p["nombre"], p["total"]] for p in datos["por_pago"]],
    )
    tabla(
        "Por tipo de documento",
        ["Tipo", "Emitidos", "Cancelados"],
        [[t["nombre"], t["total"], t["cancelados"]] for t in datos["por_tipo"]],
    )
    tabla(
        "Por quien emitió",
        ["Usuario", "Emitidos", "Cancelados"],
        [[e["nombre"], e["total"], e["cancelados"]] for e in datos["por_emisor"]],
    )
    tabla(
        "Por carrera (vigentes)",
        ["Carrera", "Documentos"],
        [[c["nombre"], c["total"]] for c in datos["por_carrera"]],
    )
    hoja.column_dimensions["A"].width = 46
    for letra in "BC":
        hoja.column_dimensions[letra].width = 14


_COLUMNAS_DOCUMENTOS = [
    ("Folio", 20),
    ("Fecha", 17),
    ("Tipo", 30),
    ("Matrícula / expediente", 22),
    ("Nombre", 36),
    ("Carrera", 36),
    ("Plan", 9),
    ("Pago", 12),
    ("Folio de recibo", 18),
    ("Observaciones", 40),
    ("Emitido por", 22),
    ("Estado", 11),
    ("Motivo de cancelación", 34),
]


def _hoja_documentos(hoja, docs) -> None:
    """Hoja «Documentos»: una fila por documento."""
    _encabezado(hoja, 1, [titulo for titulo, _ in _COLUMNAS_DOCUMENTOS])
    for numero, (_, ancho) in enumerate(_COLUMNAS_DOCUMENTOS, start=1):
        hoja.column_dimensions[get_column_letter(numero)].width = ancho
    pagos = dict(Documento.Pago.choices)
    consulta = docs.select_related("tipo", "alumno", "emitido_por").order_by("fecha")
    for doc in consulta.iterator(chunk_size=500):
        emisor = doc.emitido_por
        _agregar(
            hoja,
            [
                doc.folio,
                timezone.localtime(doc.fecha).replace(tzinfo=None),
                doc.tipo.nombre,
                doc.alumno.matricula if doc.alumno else doc.datos.get("expediente"),
                doc.datos.get("nombre") or doc.alumno.nombre,
                doc.alumno.carrera if doc.alumno else "",
                doc.alumno.plan if doc.alumno else "",
                pagos.get(doc.estado_pago, doc.estado_pago),
                doc.recibo,
                doc.observaciones,
                _nombre_persona(
                    emisor.get_username(), emisor.first_name, emisor.last_name
                ),
                "Cancelado" if doc.cancelado else "Vigente",
                doc.motivo_cancelacion,
            ],
        )
        hoja.cell(row=hoja.max_row, column=2).number_format = "dd/mm/yyyy hh:mm"
    hoja.freeze_panes = "A2"
    hoja.auto_filter.ref = f"A1:{get_column_letter(len(_COLUMNAS_DOCUMENTOS))}1"


def libro_excel(docs, desde=None, hasta=None, tipo_nombre: str = "") -> bytes:
    """Libro de Excel (.xlsx) con la hoja «Resumen» y la hoja «Documentos»."""
    libro = Workbook()
    hoja_resumen = libro.active
    hoja_resumen.title = "Resumen"
    _hoja_resumen(hoja_resumen, resumen(docs, desde, hasta), desde, hasta, tipo_nombre)
    _hoja_documentos(libro.create_sheet("Documentos"), docs)
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()
