"""Huellas SHA-256: lo que permite comprobar que un documento no fue alterado.

No hay firma ni llaves que cuidar: la autenticidad la da el propio sistema, que
guarda el PDF exacto que entregó (y su huella) y responde en el portal público si
un código corresponde a algo que él emitió y sigue intacto.
"""

import hashlib
import hmac
import json
from datetime import UTC

from django.conf import settings


def sha256(contenido: bytes) -> str:
    """Huella SHA-256 (hexadecimal) de unos bytes."""
    return hashlib.sha256(contenido).hexdigest()


def payload_canonico(doc) -> bytes:
    """Datos inmutables del documento, en una forma única para calcular su huella."""
    data = {
        "folio": doc.folio,
        "tipo": doc.nombre_de_tipo,
        "fecha": doc.fecha.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S%z"),
        "datos": doc.datos,
    }
    if doc.huella_foto:  # solo si lleva foto: así no cambia la huella de lo ya emitido
        data["foto"] = doc.huella_foto
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()


def sellar_datos(doc):
    """Calcula y asigna ``huella``: la huella de los datos con que se emitió."""
    doc.huella = sha256(payload_canonico(doc))


def datos_integros(doc) -> bool:
    """Indica si los datos guardados siguen siendo los de la emisión."""
    return sha256(payload_canonico(doc)) == doc.huella


def hmac_documento(doc) -> str:
    """Sello HMAC-SHA256 con ``SELLO_CLAVE``; vacío si no está configurada."""
    clave = getattr(settings, "SELLO_CLAVE", "")
    if not clave:
        return ""
    mensaje = f"{doc.huella}|{doc.huella_pdf}|{doc.huella_foto}".encode()
    return hmac.new(clave.encode(), mensaje, hashlib.sha256).hexdigest()


def sello_integro(doc) -> bool:
    """Comprueba el sello HMAC si el documento fue sellado (compatible con previos)."""
    if not doc.sello_hmac:
        return True
    esperado = hmac_documento(doc)
    return bool(esperado) and hmac.compare_digest(esperado, doc.sello_hmac)
