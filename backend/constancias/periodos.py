"""Periodo escolar que corresponde a una fecha de expedición.

El calendario de la Facultad tiene dos semestres: enero – junio y agosto – diciembre.
Julio es de vacaciones y se queda con el semestre que acaba de terminar.
"""

from datetime import date

ULTIMO_MES_ENERO_JUNIO = 7  # julio se cuenta con enero – junio


def periodo_escolar(dia: date) -> str:
    """Periodo escolar de ``dia``: «Enero – junio 2026» o «Agosto – diciembre 2026»."""
    if dia.month <= ULTIMO_MES_ENERO_JUNIO:
        return f"Enero – junio {dia.year}"
    return f"Agosto – diciembre {dia.year}"
