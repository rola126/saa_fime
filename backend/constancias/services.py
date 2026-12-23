"""Reglas de negocio: emisión y cancelación de documentos."""

from __future__ import annotations

import smtplib
from datetime import date, datetime
from typing import Any

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils import timezone

from . import integridad
from .models import (
    Alumno,
    ArchivoPdf,
    CargaPadron,
    Documento,
    FotoDocumento,
    PlanEstudios,
    nuevo_codigo,
)
from .pdf import generar_pdf, url_verificacion


def _fecha_de_expedicion(dia: date | None) -> datetime:
    """Fecha del documento: hoy, o el día elegido (con la hora actual)."""
    ahora = timezone.now()
    if dia is None:
        return ahora
    hora = timezone.localtime(ahora).time()
    return timezone.make_aware(datetime.combine(dia, hora))


@transaction.atomic
def emitir_documento(
    *,
    usuario,
    tipo,
    datos_alumno: dict[str, Any],
    campos: dict[str, str] | None = None,
    fecha: date | None = None,
    foto: bytes | None = None,
    **pago,
) -> Documento:
    """Crea o actualiza al alumno y emite el documento, guardando su PDF exacto.

    ``campos`` son los valores ya validados de los campos propios del tipo.
    ``fecha`` es el día de expedición (si falta, hoy). ``foto`` es la fotografía ya
    procesada con ``foto.procesar``; queda sellada con el documento. ``pago`` acepta
    ``estado_pago``, ``recibo`` y ``observaciones``.

    Lanza ``pdf.TextoMuyLargoError`` (y no emite nada, ni consume folio) si el texto no
    cabe en la hoja: un documento que no se puede generar no debe existir.
    """
    plan = PlanEstudios.objects.select_related("carrera").get(
        carrera__nombre=datos_alumno["carrera"], clave=datos_alumno["plan"]
    )
    defaults = {
        "nombre": datos_alumno["nombre"].strip().upper(),
        "carrera": plan.carrera.nombre,
        "plan": plan.clave,
    }
    alumno, _ = Alumno.objects.update_or_create(
        matricula=datos_alumno["matricula"].strip(),
        defaults=defaults,
        # Con padrón cargado, quien no está en él y recibe un documento es un egresado
        # (la constancia de terminación): no pasa a ser «activo» por recibirlo.
        create_defaults={
            **defaults,
            "estado": Alumno.Estado.EGRESADO
            if CargaPadron.objects.exists()
            else Alumno.Estado.ACTIVO,
        },
    )
    datos = {
        "nombre": alumno.nombre,
        "matricula": alumno.matricula,
        "carrera": alumno.carrera,
        "plan": alumno.plan,
        "duracion": str(plan.duracion_semestres),
        **(campos or {}),
    }

    documento = Documento(
        folio=Documento.siguiente_folio(tipo),
        codigo=_codigo_libre(),
        tipo=tipo,
        tipo_nombre=tipo.nombre,
        alumno=alumno,
        emitido_por=usuario,
        fecha=_fecha_de_expedicion(fecha),
        datos=datos,
        huella_foto=integridad.sha256(foto) if foto else "",
        **pago,
    )
    integridad.sellar_datos(documento)
    documento.save()
    if foto:
        FotoDocumento.objects.create(documento=documento, imagen=foto)
    pdf_de(documento)  # si no cabe en la hoja, la transacción se revierte
    return documento


def _codigo_libre() -> str:
    """Código de verificación que ningún documento usa todavía."""
    while True:
        codigo = nuevo_codigo()
        if not Documento.objects.filter(codigo=codigo).exists():
            return codigo


def pdf_de(documento: Documento) -> bytes:
    """PDF del documento: el que se entregó al emitirlo, siempre el mismo.

    Al emitir se dibuja una sola vez y se guarda con su huella; después solo se
    devuelve lo guardado, así que editar la plantilla no altera lo ya emitido.
    Un documento anterior a esta mecánica se congela la primera vez que se pide.
    """
    guardado = ArchivoPdf.objects.filter(documento=documento).first()
    if guardado:
        return bytes(guardado.contenido)
    contenido = generar_pdf(documento)
    ArchivoPdf.objects.create(documento=documento, contenido=contenido)
    documento.huella_pdf = integridad.sha256(contenido)
    documento.save(update_fields=["huella_pdf"])
    return contenido


class CorreoNoEnviadoError(Exception):
    """El servidor de correo no pudo entregar el mensaje."""


def enviar_por_correo(documento: Documento, destinatario: str) -> None:
    """Manda el PDF del documento (el mismo que se descarga) a ``destinatario``.

    Quien llama ya comprobó que el documento puede entregarse (no cancelado ni «No
    pagado»). Lanza ``CorreoNoEnviadoError`` si el servidor de correo falla; no se
    guarda la dirección: el sistema no conserva correos de nadie.
    """
    tipo = documento.nombre_de_tipo
    folio = f" con folio {documento.folio}" if documento.folio else ""
    mensaje = EmailMessage(
        subject=f"{tipo} {documento.folio or ''}".strip(),
        body=(
            "Hola:\n\n"
            f"Se adjunta su documento «{tipo}»{folio}, "
            f"expedido por la {settings.DEPENDENCIA}, {settings.UNIDAD}.\n\n"
            "Puede comprobar que es auténtico leyendo el código QR de la hoja o en:\n"
            f"{url_verificacion(documento)}\n\n"
            "Este mensaje se envió de forma automática; no es necesario responderlo.\n"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[destinatario],
    )
    mensaje.attach(documento.archivo_pdf, pdf_de(documento), "application/pdf")
    try:
        mensaje.send(fail_silently=False)
    except (smtplib.SMTPException, OSError) as error:
        raise CorreoNoEnviadoError from error


def cancelar_documento(
    documento: Documento, motivo: str, usuario=None
) -> Documento:
    """Marca el documento como cancelado y lo deja pendiente de sincronizar."""
    documento.cancelado = True
    documento.motivo_cancelacion = motivo[:200]
    documento.cancelado_por = usuario
    documento.sincronizado = None
    documento.save(
        update_fields=[
            "cancelado", "motivo_cancelacion", "cancelado_por", "sincronizado"
        ]
    )  # fmt: skip
    return documento


def estado_de(documento: Documento) -> str:
    """``vigente``, ``cancelado`` o ``alterado`` (datos o PDF ya no coinciden)."""
    if not integridad.datos_integros(documento):
        return "alterado"
    archivo = ArchivoPdf.objects.filter(documento=documento).first()
    if archivo and integridad.sha256(bytes(archivo.contenido)) != documento.huella_pdf:
        return "alterado"
    if documento.huella_foto:
        foto = FotoDocumento.objects.filter(documento=documento).first()
        if not foto or integridad.sha256(bytes(foto.imagen)) != documento.huella_foto:
            return "alterado"
    return "cancelado" if documento.cancelado else "vigente"


def verificacion(documento: Documento | None) -> dict:
    """Resultado de verificación para el portal público (``None`` = no se encontró)."""
    estado = "no_encontrado" if documento is None else estado_de(documento)
    return {
        "encontrado": documento is not None,
        "estado": estado,
        "valido": estado == "vigente",
        "documento": documento,
    }
