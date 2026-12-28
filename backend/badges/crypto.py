"""Criptografía Ed25519, did:web y formato Open Badges 3.0 (OBv3 / W3C VC v2)."""

import base64
import hashlib
import json
import os
from datetime import UTC
from urllib.parse import quote, urlencode, urlparse

import jwt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from django.conf import settings
from django.utils import timezone

CONTEXTOS_OBV3 = [
    "https://www.w3.org/ns/credentials/v2",
    "https://purl.imsglobal.org/spec/ob/v3p0/context-3.0.3.json",
]
CONTEXTO_DID = [
    "https://www.w3.org/ns/did/v1",
    "https://w3id.org/security/suites/jws-2020/v1",
]
CONTEXTO_OBV3_SOLO = "https://purl.imsglobal.org/spec/ob/v3p0/context-3.0.3.json"


def _b64url_encode(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode("ascii")


def _b64url_decode(texto: str) -> bytes:
    relleno = "=" * (-len(texto) % 4)
    return base64.urlsafe_b64decode(texto + relleno)


def llave_privada() -> tuple[Ed25519PrivateKey, bool]:
    """Devuelve ``(llave_ed25519, es_propia)``.

    En producción lee ``BADGES_LLAVE_PRIVADA`` (PEM o base64 de 32 bytes).
    En desarrollo, si no se configuró, deriva una llave estable de ``SECRET_KEY``.
    """
    cruda = (settings.BADGES_LLAVE_PRIVADA or "").strip()
    if cruda:
        texto = cruda.replace("\\n", "\n")
        if texto.startswith(chr(45) * 5):
            llave = serialization.load_pem_private_key(
                texto.encode("utf-8"), password=None
            )
            if not isinstance(llave, Ed25519PrivateKey):
                raise RuntimeError("BADGES_LLAVE_PRIVADA debe ser una llave Ed25519.")
            return llave, True
        raw = _b64url_decode(texto)
        if len(raw) != 32:  # noqa: PLR2004
            raise RuntimeError(
                "BADGES_LLAVE_PRIVADA en base64 debe medir exactamente 32 bytes."
            )
        return Ed25519PrivateKey.from_private_bytes(raw), True

    semilla = hashlib.sha256(
        f"{settings.SECRET_KEY}:fime-badges-ed25519".encode()
    ).digest()
    return Ed25519PrivateKey.from_private_bytes(semilla), False


def base_url_publica(request=None) -> str:
    """URL base pública del emisor para IDs OBv3, verificaciones y did:web."""
    if os.environ.get("BADGES_BASE_URL") or settings.DOMINIOS_PUBLICOS:
        return settings.BADGES_BASE_URL.rstrip("/")
    if request is not None:
        return f"{request.scheme}://{request.get_host()}".rstrip("/")
    return settings.BADGES_BASE_URL.rstrip("/")


def did_web(base_url: str) -> str:
    """Construye el identificador ``did:web:<dominio>`` a partir de la URL base."""
    partes = urlparse(base_url)
    host = partes.hostname or "localhost"
    if partes.port:
        return f"did:web:{host}%3A{partes.port}"
    return f"did:web:{host}"


def jwk_publica(pub: Ed25519PublicKey) -> dict:
    """Representación JWK (RFC 8037) de la llave pública Ed25519."""
    raw = pub.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return {"kty": "OKP", "crv": "Ed25519", "x": _b64url_encode(raw)}


def documento_did(base_url: str) -> dict:
    """Documento W3C DID expuesto en ``/.well-known/did.json``."""
    priv, _ = llave_privada()
    did = did_web(base_url)
    metodo_id = f"{did}#key-1"
    return {
        "@context": CONTEXTO_DID,
        "id": did,
        "verificationMethod": [
            {
                "id": metodo_id,
                "type": "JsonWebKey2020",
                "controller": did,
                "publicKeyJwk": jwk_publica(priv.public_key()),
            }
        ],
        "authentication": [metodo_id],
        "assertionMethod": [metodo_id],
    }


def perfil_emisor(base_url: str) -> dict:
    """Perfil de emisor (Profile) conforme a Open Badges 3.0."""
    did = did_web(base_url)
    perfil = {
        "@context": CONTEXTO_OBV3_SOLO,
        "id": did,
        "type": ["Profile"],
        "name": settings.BADGES_EMISOR_NOMBRE,
        "url": base_url,
        "description": (
            f"Emisor oficial de insignias digitales de {settings.DEPENDENCIA}, "
            f"{settings.UNIDAD}."
        ),
    }
    if settings.BADGES_EMISOR_CORREO:
        perfil["email"] = settings.BADGES_EMISOR_CORREO
    return perfil


def logro_json(insignia, base_url: str) -> dict:
    """Objeto Achievement de Open Badges 3.0 para una insignia del catálogo."""
    datos = {
        "@context": CONTEXTO_OBV3_SOLO,
        "id": f"{base_url}/api/badges/publico/insignias/{insignia.clave}/",
        "type": ["Achievement"],
        "achievementType": insignia.tipo,
        "name": insignia.nombre,
        "description": insignia.descripcion,
        "criteria": {"narrative": insignia.criterios},
        "image": {
            "id": (
                f"{base_url}/api/badges/publico/insignias/{insignia.clave}/imagen.png"
            ),
            "type": "Image",
        },
        "creator": {
            "id": did_web(base_url),
            "type": ["Profile"],
            "name": settings.BADGES_EMISOR_NOMBRE,
        },
    }
    etiquetas = insignia.lista_etiquetas
    if etiquetas:
        datos["tag"] = etiquetas
    return datos


def _canonico_json(datos: dict) -> bytes:
    """Serialización JSON determinista (compacta, llaves ordenadas, UTF-8)."""
    return json.dumps(
        datos,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _iso_utc(momento) -> str:
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _hash_correo(correo: str, sal: str) -> str:
    normalizado = correo.strip().lower()
    digest = hashlib.sha256(f"{normalizado}{sal}".encode()).hexdigest()
    return f"sha256${digest}"


def construir_y_firmar(credencial, base_url: str) -> tuple[dict, str]:
    """Construye la credencial OB 3.0 y la firma como DataIntegrityProof y VC-JWT."""
    priv, _ = llave_privada()
    did = did_web(base_url)
    metodo_id = f"{did}#key-1"
    insignia = credencial.insignia
    cred_id = f"{base_url}/api/badges/publico/credenciales/{credencial.codigo}/"

    achievement = {
        "id": f"{base_url}/api/badges/publico/insignias/{insignia.clave}/",
        "type": ["Achievement"],
        "achievementType": insignia.tipo,
        "name": insignia.nombre,
        "description": insignia.descripcion,
        "criteria": {"narrative": insignia.criterios},
        "image": {
            "id": f"{cred_id}imagen.png",
            "type": "Image",
        },
    }
    if insignia.lista_etiquetas:
        achievement["tag"] = insignia.lista_etiquetas

    subject: dict = {
        "type": ["AchievementSubject"],
        "name": credencial.receptor_nombre,
        "achievement": achievement,
    }
    if credencial.receptor_correo and credencial.sal_correo:
        subject["identifier"] = [
            {
                "type": "IdentityObject",
                "identityType": "emailAddress",
                "identityHash": _hash_correo(
                    credencial.receptor_correo, credencial.sal_correo
                ),
                "salt": credencial.sal_correo,
                "hashed": True,
            }
        ]

    issuer = {
        "id": did,
        "type": ["Profile"],
        "name": settings.BADGES_EMISOR_NOMBRE,
        "url": base_url,
    }
    if settings.BADGES_EMISOR_CORREO:
        issuer["email"] = settings.BADGES_EMISOR_CORREO

    sin_proof: dict = {
        "@context": CONTEXTOS_OBV3,
        "id": cred_id,
        "type": ["VerifiableCredential", "OpenBadgeCredential"],
        "name": insignia.nombre,
        "issuer": issuer,
        "validFrom": _iso_utc(credencial.emitida_en),
        "credentialSubject": subject,
        "credentialStatus": {
            "id": f"{base_url}/api/badges/publico/revocaciones/#{credencial.codigo}",
            "type": "1EdTechRevocationList",
        },
    }
    if credencial.vence_en is not None:
        sin_proof["validUntil"] = _iso_utc(credencial.vence_en)

    if credencial.evidencia_url or credencial.evidencia_nota:
        evidencia: dict = {"type": ["Evidence"]}
        if credencial.evidencia_url:
            evidencia["id"] = credencial.evidencia_url
        if credencial.evidencia_nota:
            evidencia["narrative"] = credencial.evidencia_nota
        sin_proof["evidence"] = [evidencia]

    firma = priv.sign(_canonico_json(sin_proof))
    con_proof = {
        **sin_proof,
        "proof": {
            "type": "DataIntegrityProof",
            "cryptosuite": "eddsa-jcs-2022",
            "created": _iso_utc(credencial.emitida_en),
            "verificationMethod": metodo_id,
            "proofPurpose": "assertionMethod",
            "proofValue": "u" + _b64url_encode(firma),
        },
    }

    jwt_firmado = jwt.encode(
        sin_proof,
        priv,
        algorithm="EdDSA",
        headers={"kid": metodo_id, "typ": "vc+jwt"},
    )
    return con_proof, jwt_firmado


def verificar_credencial_json(payload: dict) -> bool:
    """Verifica la firma Ed25519 (DataIntegrityProof) de una credencial OBv3."""
    if not isinstance(payload, dict):
        return False
    proof = payload.get("proof")
    if not isinstance(proof, dict):
        return False
    valor = proof.get("proofValue")
    if not isinstance(valor, str) or not valor.startswith("u"):
        return False
    sin_proof = {k: v for k, v in payload.items() if k != "proof"}
    try:
        priv, _ = llave_privada()
        pub = priv.public_key()
        firma = _b64url_decode(valor[1:])
        pub.verify(firma, _canonico_json(sin_proof))
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


def verificar_jwt(token: str) -> dict | None:
    """Verifica y decodifica un VC-JWT firmado con EdDSA por la FIME."""
    if not token or not isinstance(token, str):
        return None
    try:
        priv, _ = llave_privada()
        pub = priv.public_key()
        datos = jwt.decode(token.strip(), pub, algorithms=["EdDSA"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None
    return datos if isinstance(datos, dict) else None


def url_linkedin(credencial, base_url: str) -> str:
    """Enlace oficial para agregar la insignia a Licencias y certificaciones."""
    emitida = timezone.localtime(credencial.emitida_en)
    params = {
        "startTask": "CERTIFICATION_NAME",
        "name": credencial.insignia.nombre,
        "organizationName": settings.BADGES_EMISOR_NOMBRE,
        "issueYear": str(emitida.year),
        "issueMonth": str(emitida.month),
        "certId": credencial.folio,
        "certUrl": f"{base_url}/insignia/{quote(credencial.codigo)}",
    }
    if credencial.vence_en is not None:
        vence = timezone.localtime(credencial.vence_en)
        params["expirationYear"] = str(vence.year)
        params["expirationMonth"] = str(vence.month)
    return f"https://www.linkedin.com/profile/add?{urlencode(params)}"
