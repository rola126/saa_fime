"""Referencia de pago: año(2) concepto(2) matrícula(8) consecutivo(2) verificador(1)."""

import re


def digito_verificador(base: str) -> str:
    """Dígito de Luhn (módulo 10) que va después de ``base``."""
    suma = 0
    for i, digito in enumerate(reversed(base)):
        valor = int(digito) * (2 if i % 2 == 0 else 1)
        suma += valor - 9 if valor > 9 else valor
    return str(-suma % 10)


def generar(anio: int, concepto: int, matricula: str, consecutivo: int) -> str:
    """Arma la referencia de 15 dígitos; ``ValueError`` si algún dato no cabe."""
    if not 2000 <= anio <= 2099:
        raise ValueError("El año debe estar entre 2000 y 2099.")
    if not 1 <= concepto <= 99:
        raise ValueError("La clave del concepto debe estar entre 1 y 99.")
    if not re.fullmatch(r"[0-9]{1,8}", matricula):
        raise ValueError("La matrícula debe tener de 1 a 8 dígitos.")
    if not 1 <= consecutivo <= 99:
        raise ValueError("El consecutivo debe estar entre 1 y 99.")
    base = f"{anio % 100:02d}{concepto:02d}{matricula:0>8}{consecutivo:02d}"
    return base + digito_verificador(base)
