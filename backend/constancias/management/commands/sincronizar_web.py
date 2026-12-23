"""Envía a la web de la FIME los documentos nuevos/cancelados (modelo push).

Ejecutar periódicamente con el Programador de tareas de Windows, p. ej. cada 10 min:
    python manage.py sincronizar_web

Seguridad: el cuerpo JSON va firmado con HMAC-SHA256 (cabecera X-FIME-Signature)
usando FIME_SYNC_SECRET. Se envían los datos que la web muestra al verificar (tipo de
documento, nombre y carrera del alumno) y las huellas; nunca calificaciones, matrícula,
foto ni cobro.
"""

import hashlib
import hmac
import json

import requests
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from constancias.models import Documento

LOTE = 100


def registro(d):
    """Serializa un documento con los datos mínimos que se publican en la web."""
    return {
        "folio": d.folio,
        "codigo": d.codigo,
        "tipo": d.nombre_de_tipo,
        "tipo_clave": d.tipo.clave,
        "fecha": d.fecha.isoformat(),
        "nombre": d.datos.get("nombre", ""),
        "carrera": d.datos.get("carrera", ""),
        "huella": d.huella,
        "huella_pdf": d.huella_pdf,
        "cancelado": d.cancelado,
    }


class Command(BaseCommand):
    """Envía los documentos pendientes a la web de la FIME."""

    help = "Sincroniza documentos pendientes con la web de la FIME."

    def handle(self, *args, **options):
        """Envía un lote firmado con HMAC y marca los enviados."""
        if not settings.FIME_SYNC_URL or not settings.FIME_SYNC_SECRET:
            self.stderr.write("Configura FIME_SYNC_URL y FIME_SYNC_SECRET.")
            return
        pendientes = list(
            Documento.objects.filter(sincronizado__isnull=True).select_related(
                "tipo", "alumno"
            )[:LOTE]
        )
        if not pendientes:
            self.stdout.write("Nada que sincronizar.")
            return
        cuerpo = json.dumps(
            {"documentos": [registro(d) for d in pendientes]}, ensure_ascii=False
        ).encode()
        firma = hmac.new(
            settings.FIME_SYNC_SECRET.encode(), cuerpo, hashlib.sha256
        ).hexdigest()
        try:
            r = requests.post(
                settings.FIME_SYNC_URL,
                data=cuerpo,
                timeout=30,
                headers={"Content-Type": "application/json", "X-FIME-Signature": firma},
            )
            r.raise_for_status()
        except requests.RequestException as e:
            self.stderr.write(f"Fallo de envío (se reintentará): {e}")
            return
        Documento.objects.filter(pk__in=[d.pk for d in pendientes]).update(
            sincronizado=timezone.now()
        )
        self.stdout.write(
            self.style.SUCCESS(f"{len(pendientes)} documento(s) sincronizados.")
        )
