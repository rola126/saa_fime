"""Las materias de un plan desde Excel.

Sirve el machote de aquí y también el «Formato de plan de estudios» que ya usa la
Facultad: los títulos se buscan por su nombre, porque arriba traen datos de la carrera.
Subirlo agrega las nuevas y actualiza las que ya están (por su clave); no borra ninguna.
Las optativas se dicen en «Observaciones», que ese formato ya trae: el Excel las marca,
pero no las desmarca, porque lo normal es que esa columna venga vacía.
"""

from django.db import transaction

from constancias.empleados import MachoteInvalidoError, recortar
from constancias.models import PlanEstudios
from constancias.padron import (
    PadronInvalidoError,
    _filas_crudas,
    _sin_acentos,
    _texto,
)

from .models import HORAS_MAXIMAS, Materia

# (título de la columna, campo, ancho, formato de Excel)
COLUMNAS = (
    ("Clave de materia", "clave", 20, "@"),
    ("Nombre de la materia", "nombre", 46, "General"),
    ("HT", "horas_teoria", 8, "0"),
    ("HP", "horas_practica", 8, "0"),
    ("Semestre", "semestre", 12, "0"),
    ("Observaciones", "observaciones", 24, "General"),
)
_CAMPOS = ("nombre", "horas_teoria", "horas_practica", "semestre", "optativa")
_ENCABEZADO_EN = 30  # antes vienen los datos de la carrera


def _filas(contenido: bytes) -> tuple[list[list], int, dict[str, int]]:
    """Todo lo que trae, el renglón de los títulos y en qué columna está cada dato."""
    try:
        filas = _filas_crudas(contenido)
    except PadronInvalidoError as error:
        msg = "No se pudo leer el archivo: súbelo en Excel (.xlsx o .xls)."
        raise MachoteInvalidoError([msg]) from error
    buscados = {_sin_acentos(titulo): campo for titulo, campo, *_ in COLUMNAS}
    opcional = {_sin_acentos("Observaciones")}
    for numero, fila in enumerate(filas[:_ENCABEZADO_EN]):
        titulos = [_sin_acentos(_texto(c)) for c in fila]
        if all(b in titulos for b in buscados.keys() - opcional):
            columnas = {
                c: titulos.index(b) for b, c in buscados.items() if b in titulos
            }
            return filas, numero, columnas
    titulos = ", ".join(titulo for titulo, *_ in COLUMNAS[:-1])
    msg = f"No encontré los títulos de las columnas: {titulos}. Usa el machote."
    raise MachoteInvalidoError([msg])


def _es_de_otro_plan(filas: list[list], plan: PlanEstudios) -> str:
    """La clave que trae el formato, si es la de otro plan de la Facultad."""
    for fila in filas:
        if _sin_acentos(_texto(fila[0] if fila else "")) == "CLAVE DE LA CARRERA":
            clave = _texto(fila[1] if len(fila) > 1 else "").upper()
            otro = clave != plan.clave.upper() and PlanEstudios.objects.filter(
                clave__iexact=clave
            )
            return clave if otro and otro.exists() else ""
    return ""


def _entero(celda, minimo: int, maximo: int) -> int | None:
    """El número de la celda (vacía es 0); ``None`` si no lo es o se sale."""
    texto = _texto(celda) or "0"
    if not (texto.isascii() and texto.isdigit()):
        return None
    numero = int(texto[:4])
    return numero if minimo <= numero <= maximo else None


def _leer(contenido: bytes, plan: PlanEstudios) -> dict[str, dict]:
    """``{clave: datos}``; si algún renglón está mal no se carga ninguno."""
    filas, titulos, columnas = _filas(contenido)
    if clave := _es_de_otro_plan(filas[:titulos], plan):
        msg = f"El archivo es del plan {clave} y elegiste el {plan.clave}."
        raise MachoteInvalidoError([msg])
    leidas, errores = {}, []
    for numero, fila in enumerate(filas[titulos + 1 :], start=titulos + 2):
        crudo = {c: fila[i] if i < len(fila) else None for c, i in columnas.items()}
        if not any(_texto(v) for c, v in crudo.items() if c != "observaciones"):
            continue
        clave, nombre = _texto(crudo["clave"]).upper(), _texto(crudo["nombre"])
        teoria = _entero(crudo["horas_teoria"], 0, HORAS_MAXIMAS)
        practica = _entero(crudo["horas_practica"], 0, HORAS_MAXIMAS)
        semestre = _entero(crudo["semestre"], 1, plan.duracion_semestres)
        mal = []
        if not clave or len(clave) > 20:  # noqa: PLR2004
            mal.append("falta la clave o pasa de 20 caracteres")
        elif clave in leidas:
            mal.append(f"la clave {clave} está repetida")
        if not nombre or len(nombre) > 160:  # noqa: PLR2004
            mal.append("falta el nombre o es demasiado largo")
        if teoria is None or practica is None or not teoria + practica:
            mal.append(f"revisa HT y HP: horas a la semana, hasta {HORAS_MAXIMAS}")
        if semestre is None:
            mal.append(f"el semestre va de 1 a {plan.duracion_semestres}")
        if mal:
            errores.append(f"Fila {numero}: {'; '.join(mal)}.")
        leidas[clave] = {
            "nombre": nombre,
            "horas_teoria": teoria,
            "horas_practica": practica,
            "semestre": semestre,
        }
        if _sin_acentos(_texto(crudo.get("observaciones"))).startswith("OPTATIVA"):
            leidas[clave]["optativa"] = True
    if errores:
        raise MachoteInvalidoError(recortar(errores))
    if not leidas:
        raise MachoteInvalidoError(["El archivo no trae ninguna materia."])
    return leidas


@transaction.atomic
def cargar(contenido: bytes, plan: PlanEstudios) -> dict[str, int]:
    """Agrega y actualiza las materias del plan; devuelve cuántas de cada cosa."""
    leidas = _leer(contenido, plan)
    ya = {m.clave: m for m in Materia.objects.filter(plan=plan)}
    nuevas = [
        Materia(plan=plan, clave=c, **d) for c, d in leidas.items() if c not in ya
    ]
    cambiadas = []
    for clave in leidas.keys() & ya.keys():
        cambios = {c: v for c, v in leidas[clave].items() if getattr(ya[clave], c) != v}
        for campo, valor in cambios.items():
            setattr(ya[clave], campo, valor)
        if cambios:
            cambiadas.append(ya[clave])
    Materia.objects.bulk_create(nuevas)
    Materia.objects.bulk_update(cambiadas, _CAMPOS)
    return {
        "nuevos": len(nuevas),
        "actualizados": len(cambiadas),
        "sin_cambios": len(leidas) - len(nuevas) - len(cambiadas),
    }
