"""Lee los movimientos que se bajan del banco y saca los depósitos.

Banorte los exporta en Excel (csv) o en texto. No se sabe de antemano en qué orden
vienen sus columnas: se buscan por su título. Lo demás del renglón se guarda tal cual,
porque es la evidencia de cada pago.
"""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from openpyxl.utils.datetime import from_excel

from constancias.padron import (
    PadronInvalidoError,
    _filas_crudas,
    _sin_acentos,
    _texto,
)

LARGO_DESCRIPCION = 500
_ENCABEZADO_EN = 60  # antes vienen el nombre, la cuenta y el periodo
_ABONO = re.compile(r"\b(DEPOSITOS?|ABONOS?|CREDITOS?)\b")
_NO_DESCRIBE = re.compile(r"\b(FECHA|RETIROS?|CARGOS?|DEBITOS?|SALDO|CUENTA)\b")
_MESES = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN",
          "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]  # fmt: skip
_FECHA = re.compile(r"(\d{1,4})[/.\- ](\d{1,2}|[A-Z]{3})[A-Z]*[/.\- ](\d{2,4})")
_MONTO_MAXIMO = Decimal("99999999.99")


class ArchivoInvalidoError(Exception):
    """El archivo no se pudo leer como movimientos del banco."""


@dataclass(frozen=True)
class Abono:
    """Un depósito como viene en el archivo."""

    fecha: date
    monto: Decimal
    descripcion: str


def _tablas(contenido: bytes):
    """Las formas en que se puede leer: un Excel, o un texto con cada separador."""
    if contenido.startswith(b"%PDF"):
        msg = "Es el PDF. En el banco, exporta los movimientos en Excel (csv)."
        raise ArchivoInvalidoError(msg)
    if contenido.startswith((b"PK", b"\xd0\xcf\x11\xe0")):
        try:
            yield _filas_crudas(contenido)
        except PadronInvalidoError as error:
            msg = "No se pudo abrir el Excel. Vuelve a bajarlo del banco."
            raise ArchivoInvalidoError(msg) from error
        return
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("cp1252", errors="replace")
    for separador in ",;|\t":
        try:
            yield list(csv.reader(io.StringIO(texto), delimiter=separador))
        except csv.Error:
            continue


def _encabezado(filas: list[list]) -> tuple[int, int, int, list[int]] | None:
    """Renglón de los títulos y columnas de fecha, de depósito y las que describen."""
    for numero, fila in enumerate(filas[:_ENCABEZADO_EN]):
        titulos = [_sin_acentos(_texto(c)) for c in fila]
        fechas = [i for i, t in enumerate(titulos) if t.startswith("FECHA")]
        abonos = [
            i for i, t in enumerate(titulos) if i not in fechas and _ABONO.search(t)
        ]
        if fechas and abonos:
            # La de operación es cuando se depositó; la otra, cuando lo aplicó el banco.
            fecha = next((i for i in fechas if "OPERACION" in titulos[i]), fechas[0])
            describen = [
                i
                for i, t in enumerate(titulos)
                if i != abonos[0] and t and not _NO_DESCRIBE.search(t)
            ]
            return numero, fecha, abonos[0], describen
    return None


def _fecha(celda) -> date | None:
    """El día: 22/12/2026, 22-DIC-26, 2026-12-22 o una fecha de Excel."""
    if isinstance(celda, int | float):  # así las da un .xls
        try:
            celda = from_excel(celda)
        except (OverflowError, ValueError):
            return None
    if isinstance(celda, datetime):
        return celda.date()
    if isinstance(celda, date):
        return celda
    if not (partes := _FECHA.match(_sin_acentos(_texto(celda)))):
        return None
    uno, mes, otro = partes.groups()
    dia, anio = (otro, uno) if len(uno) == 4 else (uno, otro)
    try:
        numero = int(mes) if mes.isdigit() else _MESES.index(mes) + 1
        return date(int(anio) + (2000 if len(anio) == 2 else 0), numero, int(dia))
    except ValueError:
        return None


def _monto(celda) -> Decimal | None:
    """Pesos con centavos; ``None`` si ahí no hay un depósito."""
    if isinstance(celda, float):
        celda = round(celda, 2)
    try:
        monto = Decimal(re.sub(r"[$,\s]|MXN", "", str(celda))).quantize(Decimal("0.01"))
        return monto if 0 < monto <= _MONTO_MAXIMO else None
    except InvalidOperation:  # vacío, texto o «NaN»
        return None


def leer(contenido: bytes) -> tuple[list[Abono], list[int]]:
    """Los depósitos del archivo, y los renglones con monto cuya fecha no se entiende.

    Los retiros y los saldos ni se guardan ni se devuelven.
    """
    vistos = []
    for filas in _tablas(contenido):
        if not (hallado := _encabezado(filas)):
            llenas = [[_texto(c) for c in f if _texto(c)] for f in filas[:15]]
            vistos = max([vistos, *llenas], key=len)
            continue
        inicio, col_fecha, col_abono, describen = hallado
        abonos, sin_fecha = [], []
        for numero, fila in enumerate(filas[inicio + 1 :], start=inicio + 2):
            celda = dict(enumerate(fila)).get
            if (monto := _monto(celda(col_abono))) is None:
                continue
            if (fecha := _fecha(celda(col_fecha))) is None:
                sin_fecha.append(numero)
                continue
            texto = " ".join(filter(None, (_texto(celda(i)) for i in describen)))
            texto = texto.replace("\x00", "")[:LARGO_DESCRIPCION]
            abonos.append(Abono(fecha, monto, texto))
        if not abonos:
            msg = "El archivo no trae ningún depósito."
            if sin_fecha:
                mal = _texto(filas[sin_fecha[0] - 1][col_fecha])
                msg = f"No entiendo las fechas del archivo: «{mal[:40]}»."
            raise ArchivoInvalidoError(msg)
        return abonos, sin_fecha
    msg = "No encontré las columnas de fecha y de depósitos (o abonos)."
    if vistos:
        msg += f" Lo más parecido a unos títulos fue: {', '.join(vistos)[:200]}."
    raise ArchivoInvalidoError(msg)
