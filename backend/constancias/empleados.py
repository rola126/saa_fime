"""Empleados: el machote de Excel que se descarga, se llena y se vuelve a subir.

Subirlo agrega a quien es nuevo y actualiza a quien ya está (por su expediente). No
borra a nadie, y una celda vacía no borra lo que ya se tenía.
"""

import io
from datetime import date, datetime

import openpyxl
from django.db import transaction
from django.utils import timezone
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from .models import Empleado
from .padron import (
    TAMANO_MAXIMO,
    PadronInvalidoError,
    _filas_crudas,
    _sin_acentos,
    _texto,
)
from .pdf import caracteres_no_imprimibles
from .reportes import _agregar

# (título de la columna, campo, ancho, formato de Excel)
# El expediente va como texto para que Excel no le quite los ceros de la izquierda.
COLUMNAS = (
    ("Expediente", "expediente", 16, "@"),
    ("Nombre", "nombre", 42, "General"),
    ("Fecha de ingreso", "fecha_ingreso", 20, "dd/mm/yyyy"),
    ("Fecha de inicio de relación laboral", "fecha_relacion_laboral", 36, "dd/mm/yyyy"),
    ("Puesto", "puesto", 40, "General"),
)
_ERRORES_QUE_SE_MUESTRAN = 10
_ENCABEZADO_EN = 30  # algunos formatos traen antes los datos de la carrera


class MachoteInvalidoError(Exception):
    """El archivo no se puede cargar; ``errores`` dice por qué, uno por problema."""

    def __init__(self, errores: list[str]):
        super().__init__(" ".join(errores))
        self.errores = errores


def recortar(errores: list[str]) -> list[str]:
    """Los primeros, y cuántos faltan."""
    if (resto := len(errores) - _ERRORES_QUE_SE_MUESTRAN) <= 0:
        return errores
    return [*errores[:_ERRORES_QUE_SE_MUESTRAN], f"…y {resto} filas más."]


def tabla(contenido: bytes, columnas, opcionales=()) -> tuple[list, int, dict]:
    """Todo lo que trae, el renglón de los títulos y en qué columna está cada dato."""
    try:
        filas = _filas_crudas(contenido)
    except PadronInvalidoError as error:
        msg = "No se pudo leer el archivo: súbelo en Excel (.xlsx o .xls)."
        raise MachoteInvalidoError([msg]) from error
    buscados = {campo: _sin_acentos(titulo) for titulo, campo, *_ in columnas}
    for numero, fila in enumerate(filas[:_ENCABEZADO_EN]):
        titulos = [_sin_acentos(_texto(c)) for c in fila]
        estan = {c: titulos.index(t) for c, t in buscados.items() if t in titulos}
        if buscados.keys() - estan.keys() <= set(opcionales):
            return filas, numero, estan
    faltan = ", ".join(
        titulo for titulo, campo, *_ in columnas if campo not in opcionales
    )
    msg = f"No encontré los títulos de las columnas: {faltan}. Usa el machote."
    raise MachoteInvalidoError([msg])


def machote(nombre: str = "Empleados", columnas=COLUMNAS, filas=()) -> bytes:
    """El Excel con sus columnas, listo para llenar; vacío, o con lo que ya se sabe."""
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = nombre
    for numero, (titulo, _, ancho, formato) in enumerate(columnas, start=1):
        hoja.cell(row=1, column=numero, value=titulo).font = Font(bold=True)
        columna = hoja.column_dimensions[get_column_letter(numero)]
        columna.width = ancho
        columna.number_format = formato
    for fila in filas:
        _agregar(hoja, fila)
    hoja.freeze_panes = "A2"
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _fecha(valor) -> date | None:
    """Una celda de fecha, o el texto «31/12/2020»; ``ValueError`` si no se entiende."""
    if not _texto(valor):
        return None
    if isinstance(valor, datetime):
        dia = valor.date()
    elif isinstance(valor, date):
        dia = valor
    else:
        texto = _texto(valor).replace("-", "/")
        formato = "%Y/%m/%d" if texto[:4].isdigit() else "%d/%m/%Y"
        dia = datetime.strptime(texto, formato).date()
    if not 1940 <= dia.year <= timezone.localdate().year + 1:  # noqa: PLR2004
        raise ValueError
    return dia


def _filas(contenido: bytes) -> list[list]:
    """Filas de la primera hoja del archivo."""
    if len(contenido) > TAMANO_MAXIMO:
        raise MachoteInvalidoError(["El archivo es demasiado grande (máximo 5 MB)."])
    try:
        libro = openpyxl.load_workbook(
            io.BytesIO(contenido), read_only=True, data_only=True
        )
        try:
            return [list(f) for f in libro.worksheets[0].iter_rows(values_only=True)]
        finally:
            libro.close()
    except Exception as error:  # noqa: BLE001 - el lector lanza de todo
        msg = "No se pudo leer el archivo: sube el machote en Excel (.xlsx)."
        raise MachoteInvalidoError([msg]) from error


def _leer(contenido: bytes) -> dict[str, dict]:
    """``{expediente: datos}``; si alguna fila está mal no se carga ninguna."""
    filas = _filas(contenido)
    titulos = [_sin_acentos(_texto(c)) for c in filas[0]] if filas else []
    faltan = [t for t, *_ in COLUMNAS if _sin_acentos(t) not in titulos]
    if faltan:
        msg = f"Al archivo le faltan columnas: {', '.join(faltan)}. Usa el machote."
        raise MachoteInvalidoError([msg])
    posiciones = {
        campo: titulos.index(_sin_acentos(titulo)) for titulo, campo, *_ in COLUMNAS
    }

    leidos, errores = {}, []
    for numero, fila in enumerate(filas[1:], start=2):
        crudo = {c: fila[i] if i < len(fila) else None for c, i in posiciones.items()}
        if not any(_texto(v) for v in crudo.values()):
            continue
        datos = {c: _texto(crudo[c]) for c in ("nombre", "puesto")}
        datos["nombre"] = datos["nombre"].upper()
        expediente = _texto(crudo["expediente"])
        mal = []
        if not expediente or len(expediente) > 20:  # noqa: PLR2004
            mal.append("falta el expediente o pasa de 20 caracteres")
        elif expediente in leidos:
            mal.append(f"el expediente {expediente} está repetido")
        if not datos["nombre"]:
            mal.append("falta el nombre")
        for campo in ("nombre", "puesto"):
            if len(datos[campo]) > 200:  # noqa: PLR2004
                mal.append(f"el {campo} es demasiado largo")
            if raros := caracteres_no_imprimibles(datos[campo]):
                mal.append(f"el {campo} trae caracteres que no se imprimen: {raros}")
        for titulo, campo, *_ in COLUMNAS:
            if campo.startswith("fecha"):
                try:
                    datos[campo] = _fecha(crudo[campo])
                except ValueError:
                    mal.append(f"«{titulo}» no es una fecha (usa día/mes/año)")
        if mal:
            errores.append(f"Fila {numero}: {'; '.join(mal)}.")
        leidos[expediente] = datos

    if errores:
        raise MachoteInvalidoError(recortar(errores))
    if not leidos:
        raise MachoteInvalidoError(["El archivo no trae ningún empleado."])
    return leidos


@transaction.atomic
def cargar(contenido: bytes) -> dict[str, int]:
    """Agrega y actualiza empleados; devuelve cuántos de cada cosa."""
    leidos = _leer(contenido)
    existentes = {
        e.expediente: e for e in Empleado.objects.filter(expediente__in=list(leidos))
    }
    nuevos, actualizados = [], []
    for expediente, datos in leidos.items():
        empleado = existentes.get(expediente)
        if empleado is None:
            nuevos.append(Empleado(expediente=expediente, **datos))
            continue
        # Una celda vacía no borra lo que ya se tenía.
        cambios = {
            c: v
            for c, v in datos.items()
            if v not in (None, "") and getattr(empleado, c) != v
        }
        if cambios:
            for campo, valor in cambios.items():
                setattr(empleado, campo, valor)
            actualizados.append(empleado)
    Empleado.objects.bulk_create(nuevos, batch_size=500)
    Empleado.objects.bulk_update(
        actualizados, [campo for _, campo, *_ in COLUMNAS[1:]], batch_size=500
    )
    return {
        "nuevos": len(nuevos),
        "actualizados": len(actualizados),
        "sin_cambios": len(leidos) - len(nuevos) - len(actualizados),
    }
