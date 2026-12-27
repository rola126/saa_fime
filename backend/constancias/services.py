"""Reglas de negocio: emisión y cancelación de documentos."""

from __future__ import annotations

import smtplib
from base64 import b64encode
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
    CampoTipo,
    CargaPadron,
    Documento,
    FotoDocumento,
    PlanEstudios,
    nuevo_codigo,
)
from .pdf import fecha_larga, generar_pdf, url_verificacion
from .periodos import antiguedad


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
    datos_alumno: dict[str, Any] | None = None,
    empleado=None,
    campos: dict[str, str] | None = None,
    fecha: date | None = None,
    foto: bytes | None = None,
    **pago,
) -> Documento:
    """Emite el documento de un alumno o de un empleado, guardando su PDF exacto.

    Con ``datos_alumno`` crea o actualiza al alumno; con ``empleado`` usa sus datos.

    ``campos`` son los valores ya validados de los campos propios del tipo.
    ``fecha`` es el día de expedición (si falta, hoy). ``foto`` es la fotografía ya
    procesada con ``foto.procesar``; queda sellada con el documento. ``pago`` acepta
    ``estado_pago``, ``recibo`` y ``observaciones``.

    Lanza ``pdf.TextoMuyLargoError`` (y no emite nada, ni consume folio) si el texto no
    cabe en la hoja: un documento que no se puede generar no debe existir.
    """
    if empleado:
        dia = fecha or timezone.localdate()
        alumno, datos = None, _datos_de_empleado(empleado, dia)
    else:
        alumno, datos = _registrar_alumno(datos_alumno, tipo)
    datos.update(campos or {})

    documento = Documento(
        folio=Documento.siguiente_folio(tipo),
        codigo=_codigo_libre(),
        tipo=tipo,
        tipo_nombre=tipo.nombre,
        alumno=alumno,
        empleado=empleado,
        con_validacion=tipo.lleva_validacion,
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


def muestra_de(documento: Documento) -> bytes:
    """La hoja de un documento que no se va a guardar, para revisarla antes.

    Sin folio ni código reales y con un letrero cruzado: si no, serviría para entregar
    un documento «No pagado».
    """
    documento.folio = documento.folio and "VISTA-PREVIA"
    documento.codigo = "VISTAPREVIAX"
    return generar_pdf(documento, muestra=True)


def captura_de(documento: Documento) -> dict[str, Any]:
    """Lo que se capturó al emitirlo, tal como lo recibe la emisión de otro."""
    datos = documento.datos
    if documento.empleado_id:
        quien = {"expediente": datos["expediente"]}
    else:
        claves = ("matricula", "nombre", "carrera", "plan")
        quien = {"alumno": {clave: datos[clave] for clave in claves}}
    automaticos = (CampoTipo.Tipo.PERIODO, CampoTipo.Tipo.VACACIONES)
    foto = FotoDocumento.objects.filter(documento=documento).first()
    return {
        **quien,
        "tipo": documento.tipo_id,
        "campos": {
            campo.clave: datos[campo.clave]
            for campo in documento.tipo.campos.all()
            if campo.clave in datos and campo.tipo not in automaticos
        },
        "foto": f"data:image/jpeg;base64,{b64encode(foto.imagen).decode()}"
        if foto
        else "",
        "estado_pago": documento.estado_pago,
        "recibo": documento.recibo,
        "observaciones": documento.observaciones,
    }


def _datos_de_empleado(empleado, dia: date) -> dict[str, str]:
    """Lo que la hoja dice del empleado; lo que no se tiene, no se anota."""
    datos = {"nombre": empleado.nombre, "expediente": empleado.expediente}
    if empleado.puesto:
        datos["puesto"] = empleado.puesto
    if empleado.fecha_ingreso:
        datos["fecha_ingreso"] = fecha_larga(empleado.fecha_ingreso)
    desde = empleado.fecha_relacion_laboral
    if desde:
        datos["fecha_relacion_laboral"] = fecha_larga(desde)
        if tiempo := antiguedad(desde, dia):
            datos["antiguedad"] = tiempo
    return datos


def _registrar_alumno(
    datos_alumno: dict[str, Any], tipo
) -> tuple[Alumno, dict[str, str]]:
    """Crea o actualiza al alumno y devuelve lo que la hoja dice de él."""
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
        # (la de terminación) o causó baja (la de estudios parciales): no pasa a ser
        # «activo» por recibirlo.
        create_defaults={
            **defaults,
            "estado": tipo.para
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
    }
    return alumno, datos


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
    documento.sello_hmac = integridad.hmac_documento(documento)
    documento.save(update_fields=["huella_pdf", "sello_hmac"])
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
    comprobar = (
        "Puede comprobar que es auténtico leyendo el código QR de la hoja o en:\n"
        f"{url_verificacion(documento)}\n\n"
        if documento.con_validacion
        else ""
    )
    mensaje = EmailMessage(
        subject=f"{tipo} {documento.folio or ''}".strip(),
        body=(
            "Hola:\n\n"
            f"Se adjunta su documento «{tipo}»{folio}, "
            f"expedido por la {settings.DEPENDENCIA}, {settings.UNIDAD}.\n\n"
            f"{comprobar}"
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


def cancelar_documento(documento: Documento, motivo: str, usuario=None) -> Documento:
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
    if not integridad.sello_integro(documento):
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
