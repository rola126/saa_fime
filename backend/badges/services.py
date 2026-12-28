"""Lógica de negocio del módulo Badges (Open Badges 3.0)."""

import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from constancias.models import Alumno, Empleado

from .crypto import (
    construir_y_firmar,
    did_web,
    jwk_publica,
    llave_privada,
    url_linkedin,
)
from .models import Credencial, Insignia


def emitir_credencial(
    *,
    insignia: Insignia,
    usuario,
    base_url: str,
    alumno: Alumno | None = None,
    empleado: Empleado | None = None,
    receptor_nombre: str = "",
    receptor_correo: str = "",
    evidencia_url: str = "",
    evidencia_nota: str = "",
    vence_en=None,
) -> Credencial:
    """Crea y firma criptográficamente una nueva credencial Open Badges 3.0."""
    if not insignia.activa:
        raise ValidationError({"insignia": "Esta insignia está desactivada."})
    if alumno and empleado:
        raise ValidationError("Elige solo alumno, solo empleado o receptor externo.")

    nombre = (receptor_nombre or "").strip()
    correo = (receptor_correo or "").strip()
    if alumno:
        nombre = alumno.nombre
        correo = correo or (alumno.correo or "")
    elif empleado:
        nombre = empleado.nombre
    if not nombre:
        raise ValidationError({"receptor_nombre": "Indica el nombre del receptor."})

    ahora = timezone.now()
    vigencia = vence_en
    if vigencia is None and insignia.vigencia_dias:
        vigencia = ahora + timedelta(days=insignia.vigencia_dias)

    sal = secrets.token_hex(16) if correo else ""

    with transaction.atomic():
        cred = Credencial.objects.create(
            insignia=insignia,
            alumno=alumno,
            empleado=empleado,
            receptor_nombre=nombre,
            receptor_correo=correo,
            evidencia_url=(evidencia_url or "").strip(),
            evidencia_nota=(evidencia_nota or "").strip(),
            emitida_en=ahora,
            vence_en=vigencia,
            emitida_por=usuario,
            sal_correo=sal,
        )
        json_ld, jwt_firmado = construir_y_firmar(cred, base_url)
        cred.credencial_json = json_ld
        cred.jwt_firmado = jwt_firmado
        cred.save(update_fields=["credencial_json", "jwt_firmado"])
    return cred


def _tiene_vigente(
    insignia: Insignia,
    *,
    alumno: Alumno | None = None,
    empleado: Empleado | None = None,
    correo: str = "",
) -> bool:
    ahora = timezone.now()
    qs = Credencial.objects.filter(insignia=insignia, revocada_en__isnull=True).filter(
        Q(vence_en__isnull=True) | Q(vence_en__gte=ahora)
    )
    if alumno:
        return qs.filter(alumno=alumno).exists()
    if empleado:
        return qs.filter(empleado=empleado).exists()
    if correo:
        return qs.filter(
            alumno__isnull=True, empleado__isnull=True, receptor_correo__iexact=correo
        ).exists()
    return False


def emitir_masivo(
    *,
    insignia: Insignia,
    usuario,
    base_url: str,
    matriculas: list[str] | None = None,
    expedientes: list[str] | None = None,
    externos: list[dict] | None = None,
    evidencia_url: str = "",
    evidencia_nota: str = "",
    vence_en=None,
) -> dict:
    """Emite una insignia en lote omitiendo duplicados vigentes."""
    if not insignia.activa:
        raise ValidationError({"insignia": "Esta insignia está desactivada."})

    emitidas: list[Credencial] = []
    omitidas: list[dict] = []
    errores: list[dict] = []

    for mat in dict.fromkeys(m.strip() for m in (matriculas or []) if m.strip()):
        alumno = Alumno.objects.filter(matricula=mat).first()
        if not alumno:
            errores.append({"referencia": mat, "motivo": "Matrícula no encontrada."})
            continue
        if _tiene_vigente(insignia, alumno=alumno):
            omitidas.append(
                {
                    "referencia": mat,
                    "nombre": alumno.nombre,
                    "motivo": "Ya tiene esta insignia vigente.",
                }
            )
            continue
        emitidas.append(
            emitir_credencial(
                insignia=insignia,
                usuario=usuario,
                base_url=base_url,
                alumno=alumno,
                evidencia_url=evidencia_url,
                evidencia_nota=evidencia_nota,
                vence_en=vence_en,
            )
        )

    for exp in dict.fromkeys(e.strip() for e in (expedientes or []) if e.strip()):
        empleado = Empleado.objects.filter(expediente=exp).first()
        if not empleado:
            errores.append({"referencia": exp, "motivo": "Expediente no encontrado."})
            continue
        if _tiene_vigente(insignia, empleado=empleado):
            omitidas.append(
                {
                    "referencia": exp,
                    "nombre": empleado.nombre,
                    "motivo": "Ya tiene esta insignia vigente.",
                }
            )
            continue
        emitidas.append(
            emitir_credencial(
                insignia=insignia,
                usuario=usuario,
                base_url=base_url,
                empleado=empleado,
                evidencia_url=evidencia_url,
                evidencia_nota=evidencia_nota,
                vence_en=vence_en,
            )
        )

    for ext in externos or []:
        nombre = (ext.get("nombre") or "").strip()
        correo = (ext.get("correo") or "").strip()
        if not nombre:
            errores.append({"referencia": correo or "?", "motivo": "Falta el nombre."})
            continue
        if correo and _tiene_vigente(insignia, correo=correo):
            omitidas.append(
                {
                    "referencia": correo,
                    "nombre": nombre,
                    "motivo": "Ya tiene esta insignia vigente.",
                }
            )
            continue
        emitidas.append(
            emitir_credencial(
                insignia=insignia,
                usuario=usuario,
                base_url=base_url,
                receptor_nombre=nombre,
                receptor_correo=correo,
                evidencia_url=evidencia_url,
                evidencia_nota=evidencia_nota,
                vence_en=vence_en,
            )
        )

    return {"emitidas": emitidas, "omitidas": omitidas, "errores": errores}


def revocar_credencial(credencial: Credencial, usuario, motivo: str) -> Credencial:
    """Revoca una credencial sin borrarla para que siga constando en la lista OBv3."""
    limpio = (motivo or "").strip()
    if not limpio:
        raise ValidationError({"motivo": "Escribe el motivo de revocación."})
    if credencial.revocada_en is not None:
        raise ValidationError("Esta credencial ya fue revocada.")
    credencial.revocada_en = timezone.now()
    credencial.motivo_revocacion = limpio[:300]
    credencial.revocada_por = usuario
    credencial.save(update_fields=["revocada_en", "motivo_revocacion", "revocada_por"])
    return credencial


def para_portal(alumno: Alumno, base_url: str) -> list[dict]:
    """Insignias de un alumno para la pestaña «Insignias» de ``/alumnos``."""
    qs = (
        Credencial.objects.filter(alumno=alumno)
        .select_related("insignia")
        .defer("insignia__imagen_png", "credencial_json", "jwt_firmado")
        .order_by("-emitida_en", "-id")
    )
    return [
        {
            "id": c.id,
            "folio": c.folio,
            "codigo": c.codigo,
            "codigo_formateado": c.codigo_formateado,
            "insignia_nombre": c.insignia.nombre,
            "insignia_clave": c.insignia.clave,
            "insignia_tipo": c.insignia.tipo,
            "insignia_tipo_texto": c.insignia.get_tipo_display(),
            "descripcion": c.insignia.descripcion,
            "criterios": c.insignia.criterios,
            "etiquetas": c.insignia.lista_etiquetas,
            "estado": c.estado,
            "emitida_en": c.emitida_en,
            "vence_en": c.vence_en,
            "revocada_en": c.revocada_en,
            "motivo_revocacion": c.motivo_revocacion,
            "evidencia_url": c.evidencia_url,
            "evidencia_nota": c.evidencia_nota,
            "url_linkedin": url_linkedin(c, base_url),
        }
        for c in qs
    ]


def resumen_modulo(base_url: str) -> dict:
    """Resumen de catálogo, emisiones y metadatos criptográficos para Inicio/UI."""
    ahora = timezone.now()
    inicio_mes = ahora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    priv, llave_propia = llave_privada()
    did = did_web(base_url)
    return {
        "insignias_activas": Insignia.objects.filter(activa=True).count(),
        "insignias_totales": Insignia.objects.count(),
        "emitidas_vigentes": Credencial.objects.filter(revocada_en__isnull=True)
        .filter(Q(vence_en__isnull=True) | Q(vence_en__gte=ahora))
        .count(),
        "emitidas_mes": Credencial.objects.filter(emitida_en__gte=inicio_mes).count(),
        "vencidas": Credencial.objects.filter(
            revocada_en__isnull=True, vence_en__lt=ahora
        ).count(),
        "revocadas": Credencial.objects.filter(revocada_en__isnull=False).count(),
        "did": did,
        "url_did": f"{base_url}/.well-known/did.json",
        "url_emisor": f"{base_url}/api/badges/publico/emisor/",
        "url_revocaciones": f"{base_url}/api/badges/publico/revocaciones/",
        "llave_propia": llave_propia,
        "public_key_jwk": jwk_publica(priv.public_key()),
    }
