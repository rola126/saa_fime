"""Entrar en las pruebas como se entra al sistema: con contraseña y código."""

import time

from acceso import segundo_paso
from acceso.models import SegundoPaso


def codigo_de(usuario, salto=0) -> str:
    """El código que muestra ahora la app de ``usuario`` (o el de otro periodo)."""
    paso, _ = SegundoPaso.objects.get_or_create(usuario=usuario)
    periodo = int(time.time()) // segundo_paso.PERIODO + salto
    return segundo_paso._codigo(segundo_paso._clave(paso), periodo)
