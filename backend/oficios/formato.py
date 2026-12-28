"""Parser seguro de formato rico para oficios (compartido por PDF y Word .docx).

Soporta:
- Párrafos con alineación opcional al inicio: ``[centro] ``, ``[derecha] ``,
  ``[izquierda] ``, ``[sangria] `` (combinables, ej. ``[centro] ``).
- Subtítulos: ``## Título``.
- Listas con viñetas (``- `` o ``* ``) y numeradas (``1. ``).
- Tablas pipe (``| Col 1 | Col 2 |`` con fila separadora ``| --- | --- |`` opcional).
- Regla horizontal (``---``) y salto de página (``[salto]``).
- Marcas en línea seguras: ``**negrita**``, ``*cursiva*``, ``__subrayado__`` y las
  etiquetas simples ``<b>``, ``<i>``, ``<u>``. Nunca interpreta HTML arbitrario.
"""

import re
from dataclasses import dataclass, field

from constancias.pdf import escape

_REEMPLAZOS_CP1252 = {
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2015": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2022": "-",
    "\u2026": "...",
    "\u2212": "-",
    "\u00a0": " ",
}

_REGEX_INLINE = re.compile(
    r"(\*\*|__|</?(?:b|i|u)>|\*(?!\s)|(?<!\s)\*)",
    re.IGNORECASE,
)
_REGEX_VINETA = re.compile(r"^\s*[-*]\s+(.*)$")
_REGEX_NUMERADA = re.compile(r"^\s*\d+[.)]\s+(.*)$")
_REGEX_SEPARADOR_TABLA = re.compile(r"^\|?[\s:\-|]+\|?$")
_REGEX_REGLA = re.compile(r"^-{3,}\s*$")
_REGEX_PREFIJO_PARRAFO = re.compile(
    r"^\[(centro|derecha|izquierda|sangria)\]\s*",
    re.IGNORECASE,
)

MAX_COLUMNAS_TABLA = 8


@dataclass(frozen=True)
class Run:
    """Fragmento de texto con estilos booleanos seguros."""

    texto: str
    negrita: bool = False
    cursiva: bool = False
    subrayado: bool = False


@dataclass
class Bloque:
    """Bloque estructural del cuerpo de un oficio."""

    tipo: str  # parrafo | subtitulo | lista | tabla | regla | salto
    alineacion: str = "justify"  # justify | center | right | left
    sangria: bool = False
    ordenada: bool = False
    con_encabezado: bool = False
    runs: list[Run] = field(default_factory=list)
    lineas: list[list[Run]] = field(default_factory=list)
    items: list[list[Run]] = field(default_factory=list)
    filas: list[list[list[Run]]] = field(default_factory=list)


def normalizar_texto_pdf(texto: str) -> str:
    """Convierte caracteres fuera de CP-1252 para evitar errores en ReportLab."""
    if not texto:
        return ""
    limpio = []
    for ch in texto:
        ch = _REEMPLAZOS_CP1252.get(ch, ch)
        if ch in ("\n", "\r", "\t"):
            limpio.append(" " if ch == "\t" else ch)
            continue
        try:
            ch.encode("cp1252")
            limpio.append(ch)
        except UnicodeEncodeError:
            limpio.append("?")
    return "".join(limpio)


def _combinar_runs(runs: list[Run]) -> list[Run]:
    """Une runs adyacentes con exactamente el mismo estilo."""
    combinados: list[Run] = []
    for r in runs:
        if not r.texto:
            continue
        if (
            combinados
            and combinados[-1].negrita == r.negrita
            and combinados[-1].cursiva == r.cursiva
            and combinados[-1].subrayado == r.subrayado
        ):
            anterior = combinados[-1]
            combinados[-1] = Run(
                texto=anterior.texto + r.texto,
                negrita=anterior.negrita,
                cursiva=anterior.cursiva,
                subrayado=anterior.subrayado,
            )
        else:
            combinados.append(r)
    return combinados


def parsear_inline(texto: str) -> list[Run]:
    """Convierte texto con **negrita**, *cursiva*, __subrayado__ y <b>/<i>/<u>."""
    if not texto:
        return []
    partes = _REGEX_INLINE.split(texto)
    # Conteo de pares para evitar activar estilo si la marca queda huérfana.
    total_doble = sum(1 for p in partes if p == "**")
    total_sub = sum(1 for p in partes if p == "__")
    total_ast = sum(1 for p in partes if p == "*")

    negrita = False
    cursiva = False
    subrayado = False
    vistos_doble = 0
    vistos_sub = 0
    vistos_ast = 0

    runs: list[Run] = []
    for parte in partes:
        if not parte:
            continue
        baja = parte.lower()
        if parte == "**":
            if negrita or (total_doble - vistos_doble) >= 2:
                negrita = not negrita
                vistos_doble += 1
            else:
                runs.append(Run(parte, negrita, cursiva, subrayado))
        elif parte == "__":
            if subrayado or (total_sub - vistos_sub) >= 2:
                subrayado = not subrayado
                vistos_sub += 1
            else:
                runs.append(Run(parte, negrita, cursiva, subrayado))
        elif parte == "*":
            if cursiva or (total_ast - vistos_ast) >= 2:
                cursiva = not cursiva
                vistos_ast += 1
            else:
                runs.append(Run(parte, negrita, cursiva, subrayado))
        elif baja == "<b>":
            negrita = True
        elif baja == "</b>":
            negrita = False
        elif baja == "<i>":
            cursiva = True
        elif baja == "</i>":
            cursiva = False
        elif baja == "<u>":
            subrayado = True
        elif baja == "</u>":
            subrayado = False
        else:
            runs.append(Run(parte, negrita, cursiva, subrayado))
    return _combinar_runs(runs)


def _es_linea_tabla(linea: str) -> bool:
    limpia = linea.strip()
    return limpia.startswith("|") and "|" in limpia[1:]


def _es_separador_tabla(linea: str) -> bool:
    limpia = linea.strip()
    return bool(
        "-" in limpia and "|" in limpia and _REGEX_SEPARADOR_TABLA.fullmatch(limpia)
    )


def _celdas_de_fila(linea: str) -> list[str]:
    limpia = linea.strip()
    if limpia.startswith("|"):
        limpia = limpia[1:]
    if limpia.endswith("|"):
        limpia = limpia[:-1]
    return [c.strip() for c in limpia.split("|")[:MAX_COLUMNAS_TABLA]]


def _extraer_prefijos(linea: str) -> tuple[str, bool, str]:
    alineacion = "justify"
    sangria = False
    actual = linea
    while True:
        coincidencia = _REGEX_PREFIJO_PARRAFO.match(actual)
        if not coincidencia:
            break
        clave = coincidencia.group(1).lower()
        if clave == "centro":
            alineacion = "center"
        elif clave == "derecha":
            alineacion = "right"
        elif clave == "izquierda":
            alineacion = "left"
        elif clave == "sangria":
            sangria = True
        actual = actual[coincidencia.end() :]
    return alineacion, sangria, actual


def parsear_bloques(texto: str) -> list[Bloque]:
    """Convierte el cuerpo de un oficio en bloques estructurados seguros."""
    if not texto:
        return []
    lineas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    bloques: list[Bloque] = []
    i = 0
    total = len(lineas)

    while i < total:
        raw = lineas[i]
        limpia = raw.strip()
        if not limpia:
            i += 1
            continue

        if limpia.lower() == "[salto]":
            bloques.append(Bloque(tipo="salto"))
            i += 1
            continue

        if _REGEX_REGLA.match(limpia):
            bloques.append(Bloque(tipo="regla"))
            i += 1
            continue

        if limpia.startswith("## "):
            bloques.append(
                Bloque(tipo="subtitulo", runs=parsear_inline(limpia[3:].strip()))
            )
            i += 1
            continue

        if _es_linea_tabla(raw):
            filas_crudas: list[str] = []
            while i < total and _es_linea_tabla(lineas[i]):
                filas_crudas.append(lineas[i])
                i += 1
            con_encabezado = False
            if len(filas_crudas) >= 2 and _es_separador_tabla(filas_crudas[1]):
                con_encabezado = True
                filas_crudas.pop(1)
            filas_texto = [_celdas_de_fila(f) for f in filas_crudas if f.strip()]
            filas_texto = [f for f in filas_texto if any(c for c in f)] or [[""]]
            cols = max(2, min(MAX_COLUMNAS_TABLA, max(len(f) for f in filas_texto)))
            filas_norm = [
                [parsear_inline(f[idx] if idx < len(f) else "") for idx in range(cols)]
                for f in filas_texto
            ]
            bloques.append(
                Bloque(
                    tipo="tabla",
                    con_encabezado=con_encabezado,
                    filas=filas_norm,
                )
            )
            continue

        if _REGEX_VINETA.match(raw):
            items: list[list[Run]] = []
            while i < total and (m_item := _REGEX_VINETA.match(lineas[i])):
                items.append(parsear_inline(m_item.group(1).strip()))
                i += 1
            if items:
                bloques.append(Bloque(tipo="lista", ordenada=False, items=items))
            continue

        if _REGEX_NUMERADA.match(raw):
            items = []
            while i < total and (m_num := _REGEX_NUMERADA.match(lineas[i])):
                items.append(parsear_inline(m_num.group(1).strip()))
                i += 1
            if items:
                bloques.append(Bloque(tipo="lista", ordenada=True, items=items))
            continue

        # Párrafo normal (puede tener varias líneas unidas por salto suave).
        lineas_parrafo: list[str] = []
        while i < total:
            cand = lineas[i]
            cand_limpia = cand.strip()
            if (
                not cand_limpia
                or cand_limpia.lower() == "[salto]"
                or _REGEX_REGLA.match(cand_limpia)
                or cand_limpia.startswith("## ")
                or _es_linea_tabla(cand)
                or _REGEX_VINETA.match(cand)
                or _REGEX_NUMERADA.match(cand)
            ):
                break
            lineas_parrafo.append(cand.strip())
            i += 1
        alineacion, sangria, primera = _extraer_prefijos(lineas_parrafo[0])
        lineas_runs = [parsear_inline(primera)] + [
            parsear_inline(ln) for ln in lineas_parrafo[1:]
        ]
        bloques.append(
            Bloque(
                tipo="parrafo",
                alineacion=alineacion,
                sangria=sangria,
                lineas=lineas_runs,
            )
        )

    return bloques


def runs_a_reportlab(runs: list[Run]) -> str:
    """Convierte runs a XML seguro para ``Paragraph`` de ReportLab."""
    partes: list[str] = []
    for r in runs:
        seguro = escape(normalizar_texto_pdf(r.texto))
        if r.subrayado:
            seguro = f"<u>{seguro}</u>"
        if r.cursiva:
            seguro = f"<i>{seguro}</i>"
        if r.negrita:
            seguro = f"<b>{seguro}</b>"
        partes.append(seguro)
    return "".join(partes)
