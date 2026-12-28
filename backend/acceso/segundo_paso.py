"""El segundo paso para entrar: un código del celular que cambia cada 30 segundos.

Es el estándar RFC 6238, el de Google Authenticator, Microsoft Authenticator y otras.
Funciona igual que en el portal de pagos.
"""

import hmac
import time
from base64 import b32encode
from urllib.parse import quote

import qrcode
from django.core.cache import cache
from django.db.models import Q
from django.utils.crypto import constant_time_compare, salted_hmac

from constancias.seguridad import contar

from .models import SegundoPaso, nueva_semilla

PERIODO = 30  # segundos
EMISOR = "Sistema FIME"
INTENTOS = 10  # códigos equivocados por usuario…
VENTANA = 60 * 60  # …en una hora


class DemasiadosCodigosError(Exception):
    """Se probaron demasiados códigos equivocados con este usuario."""


def _clave(paso: SegundoPaso) -> bytes:
    """La clave que guarda la app. Un respaldo robado no basta para calcularla."""
    return salted_hmac(
        "acceso.segundo-paso", paso.semilla, algorithm="sha256"
    ).digest()[:20]


def _codigo(clave: bytes, periodo: int) -> str:
    huella = hmac.digest(clave, periodo.to_bytes(8, "big"), "sha1")
    inicio = huella[-1] & 15
    numero = int.from_bytes(huella[inicio : inicio + 4], "big") & 0x7FFFFFFF
    return f"{numero % 10**6:06d}"


def cuadros_qr(texto: str) -> list[str]:
    """El código QR por filas: ``1`` es un cuadro oscuro."""
    qr = qrcode.QRCode(border=0)
    qr.add_data(texto)
    return ["".join("1" if oscuro else "0" for oscuro in f) for f in qr.get_matrix()]


def preparar(usuario) -> dict | None:
    """Lo que hace falta para configurar la app, o ``None`` si ya la configuró."""
    paso, _ = SegundoPaso.objects.get_or_create(usuario=usuario)
    # Una clave nueva cada vez que se muestra: la que se vio antes ya no sirve.
    paso.semilla = nueva_semilla()
    if not SegundoPaso.objects.filter(pk=paso.pk, ultimo=None).update(
        semilla=paso.semilla
    ):
        return None
    clave = b32encode(_clave(paso)).decode()
    cuenta = quote(f"{EMISOR}:{usuario.get_username()}")
    uri = f"otpauth://totp/{cuenta}?secret={clave}&issuer={quote(EMISOR)}"
    return {"clave": clave, "qr": cuadros_qr(uri)}


def comprobar(usuario, codigo: str) -> bool:
    """Si el código es el vigente. Cada uno sirve una vez; el primero la configura."""
    # Se cuenta antes de comparar para que las peticiones simultáneas también cuenten.
    intentos = f"segundo-paso:{usuario.pk}"
    if contar(intentos, VENTANA) > INTENTOS:
        raise DemasiadosCodigosError
    paso = SegundoPaso.objects.filter(usuario=usuario).first()
    if paso is None:
        return False
    codigo = "".join(codigo.split())
    clave = _clave(paso)
    ahora = int(time.time()) // PERIODO
    # También el anterior y el siguiente: el reloj del celular puede ir desfasado.
    for periodo in (ahora - 1, ahora, ahora + 1):
        if constant_time_compare(codigo, _codigo(clave, periodo)):
            aceptado = SegundoPaso.objects.filter(
                Q(ultimo=None) | Q(ultimo__lt=periodo),
                pk=paso.pk,
                semilla=paso.semilla,
            ).update(ultimo=periodo)
            if aceptado:
                cache.delete(intentos)
            return bool(aceptado)
    return False
