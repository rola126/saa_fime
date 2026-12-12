"""Sello digital: huella SHA-256 + firma Ed25519 con la llave del sistema."""
import base64
import hashlib
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from django.conf import settings


def _paths():
    d = settings.KEYS_DIR
    return d / "private.pem", d / "public.pem"


def generar_llaves(forzar=False):
    priv_p, pub_p = _paths()
    if priv_p.exists() and not forzar:
        raise FileExistsError("Ya existen llaves; usa --forzar para reemplazarlas.")
    settings.KEYS_DIR.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    priv_p.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()))
    pub_p.write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))


def _privada():
    return serialization.load_pem_private_key(_paths()[0].read_bytes(), password=None)


def llave_publica_pem():
    return _paths()[1].read_text()


def payload_canonico(doc) -> bytes:
    """Datos inmutables que se firman. Cualquier cambio invalida el sello."""
    data = {
        "folio": doc.folio,
        "tipo": doc.tipo.nombre,
        "matricula": doc.alumno.matricula,
        "nombre": doc.datos.get("nombre"),
        "periodo": doc.periodo,
        "fecha": doc.fecha.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def firmar(doc):
    payload = payload_canonico(doc)
    doc.huella = hashlib.sha256(payload).hexdigest()
    doc.sello = base64.b64encode(_privada().sign(payload)).decode()


def verificar(doc) -> bool:
    try:
        pub = serialization.load_pem_public_key(_paths()[1].read_bytes())
        assert isinstance(pub, Ed25519PublicKey)
        pub.verify(base64.b64decode(doc.sello), payload_canonico(doc))
        return hashlib.sha256(payload_canonico(doc)).hexdigest() == doc.huella
    except Exception:
        return False
