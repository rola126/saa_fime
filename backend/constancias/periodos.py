"""Periodos que corresponden a una fecha de expedición: escolar y vacacional.

El calendario de la Facultad tiene dos semestres: enero – junio y agosto – diciembre.
Julio es de vacaciones y se queda con el semestre que acaba de terminar.
"""

import re
from datetime import date, timedelta

from .models import PeriodoVacacional
from .pdf import rango_de_fechas

ULTIMO_MES_ENERO_JUNIO = 7  # julio se cuenta con enero – junio
SEMESTRE = r"^20\d{2}-[12]$"  # «2027-1», enero – junio; «2027-2», agosto – diciembre


def recesos() -> list[tuple[date, date]]:
    """Los inhábiles y las vacaciones del calendario interno: de cuándo a cuándo.

    Quien pregunta por muchos días los lee una sola vez y los pasa.
    """
    from acceso.modulos import encendidos

    if "comunicacion" not in encendidos():
        return []
    from comunicacion.models import EventoCalendario

    return list(
        EventoCalendario.objects.filter(
            categoria__in=(
                EventoCalendario.Categoria.INHABIL,
                EventoCalendario.Categoria.VACACIONES,
            )
        ).values_list("inicio", "fin")
    )


def es_inhabil(dia: date, de: list[tuple[date, date]] | None = None) -> bool:
    """True si ``dia`` cae en inhábil o vacaciones del calendario interno."""
    return any(ini <= dia <= fin for ini, fin in (recesos() if de is None else de))


def habiles_despues(
    dia: date, faltan: int, de: list[tuple[date, date]] | None = None
) -> date:
    """El día en que se cumplen esos días hábiles, sin contar el primero."""
    de = recesos() if de is None else de
    for _ in range(3660):
        if not faltan:
            return dia
        dia += timedelta(days=1)
        if dia.weekday() < 5 and not es_inhabil(dia, de):  # noqa: PLR2004
            faltan -= 1
    return dia


def periodo_escolar(dia: date) -> str:
    """Periodo escolar de ``dia``: «Enero – junio 2026» o «Agosto – diciembre 2026»."""
    if dia.month <= ULTIMO_MES_ENERO_JUNIO:
        return f"Enero – junio {dia.year}"
    return f"Agosto – diciembre {dia.year}"


def semestre_de(dia: date) -> str:
    """El semestre escolar de una fecha: «2027-1» (enero – junio) o «2027-2»."""
    return f"{dia.year}-{1 if dia.month <= ULTIMO_MES_ENERO_JUNIO else 2}"


def siguiente(semestre: str) -> str:
    """El semestre que va después."""
    anio, mitad = map(int, semestre.split("-"))
    return f"{anio}-2" if mitad == 1 else f"{anio + 1}-1"


def anterior(semestre: str) -> str:
    """El semestre que va antes."""
    anio, mitad = map(int, semestre.split("-"))
    return f"{anio}-1" if mitad == 2 else f"{anio - 1}-2"  # noqa: PLR2004


def leer_semestre(celda) -> str:
    """El de una celda de Excel: «2026-2» o «Agosto – diciembre 2026»; vacío si no es.

    Excel convierte lo que se teclea como «2026-2» en el 1 de febrero de 2026.
    """
    if isinstance(celda, date):
        return f"{celda.year}-{celda.month}" if celda.month <= 2 else ""  # noqa: PLR2004
    texto = " ".join(str(celda or "").split()).upper()
    if re.match(SEMESTRE, texto):
        return texto
    escrito = re.match(r"^(ENE|AGO)\D*(20\d{2})$", texto)
    return escrito and f"{escrito[2]}-{1 if escrito[1] == 'ENE' else 2}" or ""


def antiguedad(desde: date, hasta: date) -> str:
    """Años y meses cumplidos: «15 años y 3 meses»; vacío si aún no empieza."""
    if desde > hasta:
        return ""
    meses = (hasta.year - desde.year) * 12 + hasta.month - desde.month
    meses -= hasta.day < desde.day
    anios, meses = divmod(meses, 12)
    partes = []
    if anios:
        partes.append(f"{anios} año{'s' if anios > 1 else ''}")
    if meses:
        partes.append(f"{meses} mes{'es' if meses > 1 else ''}")
    return " y ".join(partes) or "menos de un mes"


def texto_vacaciones(dia: date) -> str:
    """Las vacaciones validadas del semestre de ``dia`` (pueden ser varias) o vacío.

    Cada periodo es del semestre en que empieza: el de diciembre, aunque termine en
    enero, es de agosto – diciembre.
    """
    semestre = periodo_escolar(dia)
    rangos = [
        rango_de_fechas(p.inicio, p.fin)
        for p in PeriodoVacacional.objects.filter(validado=True)
        if periodo_escolar(p.inicio) == semestre
    ]
    if len(rangos) > 1:
        rangos = [", ".join(rangos[:-1]), rangos[-1]]
    return " y ".join(rangos)
