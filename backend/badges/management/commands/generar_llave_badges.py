"""Genera una llave privada Ed25519 en base64 para ``BADGES_LLAVE_PRIVADA``."""

import base64
import json

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core.management.base import BaseCommand

from badges.crypto import jwk_publica


class Command(BaseCommand):
    """Imprime un par Ed25519 nuevo listo para configurar en variables de entorno."""

    help = "Genera una llave Ed25519 (base64) para BADGES_LLAVE_PRIVADA."

    def handle(self, *args, **options):
        """Genera y muestra la variable de entorno y la llave pública JWK."""
        priv = Ed25519PrivateKey.generate()
        raw = priv.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )
        codificada = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
        self.stdout.write("Guarda esta variable en tu archivo .env o en Railway:")
        self.stdout.write(f"BADGES_LLAVE_PRIVADA={codificada}")
        self.stdout.write("")
        self.stdout.write(
            "Llave pública JWK (se publica sola en /.well-known/did.json):"
        )
        self.stdout.write(json.dumps(jwk_publica(priv.public_key()), indent=2))
