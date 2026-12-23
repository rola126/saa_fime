"""Periodos que corresponden a una fecha de expedición: escolar y vacacional.

El calendario de la Facultad tiene dos semestres: enero – junio y agosto – diciembre.
Julio es de vacaciones y se queda con el semestre que acaba de terminar.
"""

from datetime import date

from .models import PeriodoVacacional
from .pdf import rango_de_fechas

ULTIMO_MES_ENERO_JUNIO = 7  # julio se cuenta con enero – junio


def periodo_escolar(dia: date) -> str:
    """Periodo escolar de ``dia``: «Enero – junio 2026» o «Agosto – diciembre 2026»."""
    if dia.month <= ULTIMO_MES_ENERO_JUNIO:
        return f"Enero – junio {dia.year}"
    return f"Agosto – diciembre {dia.year}"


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
