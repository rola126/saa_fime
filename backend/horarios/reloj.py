"""Los registros del reloj checador: su archivo, o los que manda solo por red.

El archivo puede ser de cualquier marca y no se sabe qué columnas trae: en cada renglón
se busca la fecha y la hora, y el número de cada quien es la columna que más coincide
con los expedientes.

El aparato de red los manda con el protocolo ADMS (PUSH) de ZKTeco.
"""

import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.utils import timezone
from openpyxl.utils.datetime import from_excel

from constancias.models import Empleado
from constancias.padron import _texto
from pagos.banco import ArchivoInvalidoError, _tablas

from .models import Checador, Registro

_AMD = re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b")
_DMA = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
_HORA = re.compile(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\s*([ap])\.?\s*m\b)?", re.I)
_DIAS_DE_EXCEL = {0, *range(40000, 80000)}  # solo la hora, o de 2009 a 2119
ADELANTO = timedelta(minutes=5)  # lo que puede ir adelantada la hora del aparato
CALLADO = timedelta(minutes=15)  # pregunta cada 30 segundos: ya no está conectado


class RelojInvalidoError(Exception):
    """El archivo no se pudo leer como registros del reloj."""


def _leer(celda) -> tuple[date | None, list[time]]:
    """La fecha y las horas que trae una celda."""
    # Así vienen en un Excel viejo; un número entero puede ser un expediente.
    if isinstance(celda, float) and celda % 1 and int(celda) in _DIAS_DE_EXCEL:
        celda = from_excel(celda)
    if isinstance(celda, datetime):
        hora = celda.time().replace(microsecond=0, tzinfo=None)
        return celda.date(), [hora] if hora != time.min else []
    if isinstance(celda, time):
        return None, [celda.replace(microsecond=0)]
    if isinstance(celda, date):
        return celda, []
    texto = _texto(celda)
    fecha = None
    if hallada := _AMD.search(texto):
        fecha = date(*map(int, hallada.groups()))
    elif hallada := _DMA.search(texto):
        dia, mes, anio = map(int, hallada.groups())
        fecha = date(anio, mes, dia)
    horas = []
    for h, m, s, mitad in _HORA.findall(texto):
        hora = int(h)
        if mitad:
            hora = hora % 12 + (12 if mitad in "pP" else 0)
        horas.append(time(hora, int(m), int(s or 0)))
    return fecha, horas


def _numero(celda) -> str:
    """Como se compara: sin los ceros de adelante, que Excel quita."""
    return _texto(celda).strip().upper().lstrip("0")


def _renglones(filas: list[list]) -> list[tuple[dict[int, str], list[datetime]]]:
    """Los que traen fecha y hora, con sus demás celdas."""
    salida = []
    for fila in filas:
        fecha, horas, otras = None, [], {}
        for columna, celda in enumerate(fila):
            try:
                suya, suyas = _leer(celda)
            except ValueError:  # «45/13/2027»: no es una fecha
                suya, suyas = None, []
            fecha = fecha or suya
            horas += suyas
            if not suya and not suyas:
                otras[columna] = _numero(celda)
        if fecha and horas:
            salida.append((otras, [datetime.combine(fecha, h) for h in horas]))
    return salida


def _columna(renglones: list, de: dict[str, int]) -> int | None:
    """La del número: donde salen más empleados distintos."""
    quienes = defaultdict(set)
    for celdas, _ in renglones:
        for columna, numero in celdas.items():
            if numero in de:
                quienes[columna].add(numero)
    return max(quienes, key=lambda c: (len(quienes[c]), -c), default=None)


def _guardar(momentos: set[tuple[int, datetime]], checador=None) -> int:
    """Agrega los que faltaban y dice cuántos fueron."""
    with transaction.atomic():
        antes = Registro.objects.count()
        Registro.objects.bulk_create(
            (
                Registro(
                    empleado_id=pk,
                    momento=momento,
                    origen=Registro.Origen.RELOJ,
                    checador=checador,
                )
                for pk, momento in sorted(momentos)
            ),
            ignore_conflicts=True,
            batch_size=2000,
        )
        return Registro.objects.count() - antes


def _de_quien_es() -> dict[str, int]:
    """El empleado de cada número."""
    return {
        _numero(expediente): pk
        for pk, expediente in Empleado.objects.values_list("pk", "expediente")
    }


def cargar(contenido: bytes) -> dict:
    """Guarda los registros que faltaban; si no se entiende, no guarda ninguno."""
    try:
        # De cada separador, con el que mejor se parten los renglones.
        renglones = max(
            map(_renglones, _tablas(contenido)),
            key=lambda leidos: sum(1 + len(celdas) for celdas, _ in leidos),
            default=[],
        )
    except ArchivoInvalidoError as error:
        msg = "No se pudo abrir. Baja los registros del reloj en Excel o en texto."
        raise RelojInvalidoError(msg) from error
    if not renglones:
        msg = (
            "No encontré renglones con fecha y hora. Si es un Excel viejo (.xls), "
            "guárdalo como .xlsx."
        )
        raise RelojInvalidoError(msg)
    de = _de_quien_es()
    columna = _columna(renglones, de)
    momentos, desconocidos = set(), defaultdict(int)
    for celdas, horas in renglones:
        numero = celdas.get(columna, "")
        if numero in de:
            momentos |= {(de[numero], timezone.make_aware(h)) for h in horas}
        elif numero:
            desconocidos[numero] += 1
    # Con pocos, lo más seguro es que esa columna no sea la del número.
    if columna is None or sum(desconocidos.values()) > len(renglones) / 2:
        msg = (
            "Los números del reloj no coinciden con los expedientes de Personas, "
            "Empleados. No se guardó nada."
        )
        raise RelojInvalidoError(msg)
    if max(momento for _, momento in momentos) > timezone.now():
        msg = "Trae fechas que todavía no llegan: revisa que el día vaya antes del mes."
        raise RelojInvalidoError(msg)
    nuevos = _guardar(momentos)
    return {
        "nuevos": nuevos,
        "ya_estaban": len(momentos) - nuevos,
        "desconocidos": sorted(desconocidos)[:20],
    }


# --- El que se conecta por red -----------------------------------------------
def opciones(checador: Checador) -> str:
    """Lo que se le contesta al encender: qué manda, cada cuánto y con qué hora."""
    horas = timezone.localtime().utcoffset() // timedelta(hours=1)
    return "\n".join(
        [
            f"GET OPTION FROM: {checador.serie}",
            "ATTLOGStamp=None",  # todos: los repetidos no se guardan dos veces
            "OPERLOGStamp=9999",
            "ATTPHOTOStamp=None",
            "ErrorDelay=60",
            "Delay=30",
            "TransTimes=00:00;14:05",
            "TransInterval=1",
            "TransFlag=TransData AttLog",  # sin huellas, rostros ni fotos
            f"TimeZone={horas}",
            "Realtime=1",
            "Encrypt=None",
        ]
    )


def recibir(checador: Checador, texto: str) -> int:
    """Guarda lo que mandó: en cada renglón, número y hora separados por tabulador.

    Lo que no se entiende o no es de nadie se deja pasar: si se rechazara, el aparato lo
    mandaría una y otra vez y no llegaría lo demás.
    """
    de, tope = _de_quien_es(), timezone.now() + ADELANTO
    renglones = texto.splitlines()
    momentos, desconocidos, adelantado = set(), set(checador.desconocidos), False
    for renglon in renglones:
        numero, hora, *_ = [*renglon.split("\t"), ""]
        numero = _numero(numero)
        try:
            momento = timezone.make_aware(
                datetime.strptime(hora.strip(), "%Y-%m-%d %H:%M:%S")
            )
        except ValueError:
            continue
        if numero not in de:
            if numero.isalnum() and len(numero) <= 20:
                desconocidos.add(numero)
        elif momento > tope:
            adelantado = True
        else:
            momentos.add((de[numero], momento))
    _guardar(momentos, checador)
    checador.desconocidos = sorted(desconocidos)[:50]
    checador.adelantado = adelantado
    checador.save(update_fields=["desconocidos", "adelantado"])
    return len(renglones)


def sin_dueno(checador: Checador) -> list[str]:
    """Los números que mandó y que todavía no son de ningún empleado."""
    de = _de_quien_es() if checador.desconocidos else {}
    return [n for n in checador.desconocidos if n not in de]


def conectado(checador: Checador) -> bool:
    """Si respondió hace poco."""
    return bool(checador.visto and checador.visto > timezone.now() - CALLADO)
