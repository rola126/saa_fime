"""Servicios de foliación atómica, integridad QR/HMAC, firmantes y resumen."""

import hashlib
import hmac
import json
from datetime import datetime, time
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from constancias.models import Documento, nuevo_codigo, permisos_de

from . import pdf
from .models import (
    Acuerdo,
    ArchivoPdfOficio,
    AsistenteMinuta,
    FirmaPuesto,
    Minuta,
    Oficio,
    OficioFirmante,
    PuntoMinuta,
    SerieOficio,
)


def _sha256(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def _codigo_oficio_libre() -> str:
    while True:
        codigo = nuevo_codigo()
        if (
            not Oficio.objects.filter(codigo=codigo).exists()
            and not Documento.objects.filter(codigo=codigo).exists()
        ):
            return codigo


def payload_canonico_oficio(oficio: Oficio) -> bytes:
    """Datos inmutables del oficio emitido para calcular su huella SHA-256."""
    firmantes = []
    for f in oficio.firmantes.order_by("orden", "id"):
        firma_hash = _sha256(bytes(f.firma_imagen)) if f.firma_imagen else ""
        firmantes.append(
            {
                "orden": f.orden,
                "encabezado": f.encabezado,
                "nombre": f.nombre,
                "cargo": f.cargo,
                "firma_sha256": firma_hash,
            }
        )
    data = {
        "folio": oficio.folio,
        "serie": oficio.serie.prefijo,
        "fecha": oficio.fecha.isoformat(),
        "lugar": oficio.lugar or settings.CIUDAD,
        "destinatario": oficio.destinatario,
        "cargo_destinatario": oficio.cargo_destinatario,
        "dependencia": oficio.dependencia,
        "asunto": oficio.asunto,
        "cuerpo": oficio.cuerpo,
        "con_copia": oficio.con_copia,
        "incluir_lema": oficio.incluir_lema,
        "firmantes": firmantes,
    }
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def hmac_oficio(oficio: Oficio) -> str:
    """Sello HMAC-SHA256 con ``SELLO_CLAVE``; vacío si no está configurada."""
    clave = getattr(settings, "SELLO_CLAVE", "")
    if not clave:
        return ""
    mensaje = f"oficio|{oficio.huella}|{oficio.huella_pdf}".encode()
    return hmac.new(clave.encode("utf-8"), mensaje, hashlib.sha256).hexdigest()


def sello_oficio_integro(oficio: Oficio) -> bool:
    """Comprueba el sello HMAC del oficio si fue sellado al emitirse."""
    if not oficio.sello_hmac:
        return True
    esperado = hmac_oficio(oficio)
    return bool(esperado) and hmac.compare_digest(esperado, oficio.sello_hmac)


def estado_verificacion_oficio(oficio: Oficio) -> str:
    """Devuelve ``vigente``, ``cancelado`` o ``alterado``."""
    if not oficio.huella or _sha256(payload_canonico_oficio(oficio)) != oficio.huella:
        return "alterado"
    archivo = ArchivoPdfOficio.objects.filter(oficio=oficio).first()
    if not archivo or _sha256(bytes(archivo.contenido)) != oficio.huella_pdf:
        return "alterado"
    if not sello_oficio_integro(oficio):
        return "alterado"
    if oficio.estado == Oficio.Estado.CANCELADO:
        return "cancelado"
    return "vigente"


def verificar_oficio(codigo_normalizado: str) -> dict | None:
    """Consulta pública para ``/api/verificar/<codigo>/`` (None si no existe)."""
    oficio = (
        Oficio.objects.select_related("serie")
        .prefetch_related("firmantes")
        .filter(codigo=codigo_normalizado, con_validacion=True)
        .exclude(estado=Oficio.Estado.BORRADOR)
        .first()
    )
    if oficio is None:
        return None
    estado = estado_verificacion_oficio(oficio)
    fecha_emision = oficio.emitido_en
    if fecha_emision is None:
        tz = ZoneInfo(settings.TIME_ZONE)
        fecha_emision = datetime.combine(oficio.fecha, time.min, tzinfo=tz)
    detalles: list[dict[str, str]] = [{"etiqueta": "Asunto", "valor": oficio.asunto}]
    if oficio.dependencia:
        detalles.append({"etiqueta": "Dependencia", "valor": oficio.dependencia})
    firmantes = list(oficio.firmantes.all())
    if firmantes:
        nombres = ", ".join(f.nombre for f in firmantes if f.nombre)
        if nombres:
            etiqueta = "Firmantes" if len(firmantes) > 1 else "Firmante"
            detalles.append({"etiqueta": etiqueta, "valor": nombres})
    elif oficio.firmante_nombre:
        detalles.append({"etiqueta": "Firmante", "valor": oficio.firmante_nombre})
    if estado == "cancelado" and oficio.motivo_cancelacion:
        detalles.append(
            {"etiqueta": "Motivo de cancelación", "valor": oficio.motivo_cancelacion}
        )
    return {
        "encontrado": True,
        "estado": estado,
        "valido": estado == "vigente",
        "documento": {
            "tipo": f"Oficio ({oficio.serie.nombre})",
            "folio": oficio.folio,
            "codigo": oficio.codigo_visible,
            "nombre": oficio.destinatario,
            "emisor": f"{settings.DEPENDENCIA}, {settings.UNIDAD}",
            "fecha": fecha_emision.isoformat(),
            "detalles": detalles,
            "tiene_foto": False,
        },
    }


def _resolver_firma_puesto(puesto) -> bytes | None:
    if not puesto:
        return None
    puesto_id = puesto.pk if hasattr(puesto, "pk") else puesto
    dato = (
        FirmaPuesto.objects.filter(puesto_id=puesto_id)
        .values_list("imagen", flat=True)
        .first()
    )
    return bytes(dato) if dato else None


def sincronizar_firmantes(
    oficio: Oficio,
    firmantes_data: list[dict] | None,
    *,
    congelar_firmas: bool = False,
) -> None:
    """Actualiza la lista de ``OficioFirmante`` y sincroniza campos legacy."""
    if firmantes_data is None:
        if not oficio.firmantes.exists() and (
            oficio.firmante_id or oficio.firmante_nombre or oficio.firmante_cargo
        ):
            puesto = oficio.firmante
            nombre = oficio.firmante_nombre or (puesto.nombre if puesto else "")
            cargo = oficio.firmante_cargo or (puesto.cargo if puesto else "")
            OficioFirmante.objects.create(
                oficio=oficio,
                orden=1,
                encabezado="",
                puesto=puesto,
                nombre=nombre or cargo or "Firmante",
                cargo=cargo,
                usar_firma_digital=False,
            )
        return

    oficio.firmantes.all().delete()
    nuevos: list[OficioFirmante] = []
    for idx, item in enumerate(firmantes_data, start=1):
        puesto = item.get("puesto")
        nombre = (item.get("nombre") or "").strip()
        cargo = (item.get("cargo") or "").strip()
        if puesto:
            nombre = nombre or puesto.nombre
            cargo = cargo or puesto.cargo
        usar_digital = bool(item.get("usar_firma_digital", False))
        imagen = (
            _resolver_firma_puesto(puesto)
            if (congelar_firmas and usar_digital)
            else None
        )
        nuevos.append(
            OficioFirmante(
                oficio=oficio,
                orden=idx,
                encabezado=(item.get("encabezado") or "").strip(),
                puesto=puesto,
                nombre=nombre or cargo or "Firmante",
                cargo=cargo,
                usar_firma_digital=usar_digital,
                firma_imagen=imagen,
            )
        )
    if nuevos:
        OficioFirmante.objects.bulk_create(nuevos)
        primero = nuevos[0]
        oficio.firmante = primero.puesto
        oficio.firmante_nombre = primero.nombre[:120]
        oficio.firmante_cargo = primero.cargo[:200]
    else:
        oficio.firmante = None
        oficio.firmante_nombre = ""
        oficio.firmante_cargo = ""
    oficio.save(update_fields=["firmante", "firmante_nombre", "firmante_cargo"])


def _congelar_firmas_existentes(oficio: Oficio) -> None:
    """Guarda instantánea PNG de cada firmante que use firma digital."""
    for f in oficio.firmantes.select_related("puesto").all():
        if f.usar_firma_digital and f.puesto_id and not f.firma_imagen:
            imagen = _resolver_firma_puesto(f.puesto_id)
            if imagen:
                f.firma_imagen = imagen
                f.save(update_fields=["firma_imagen"])


@transaction.atomic
def _emitir_con_folio(oficio: Oficio) -> Oficio:
    """Asigna folio anual atómico, congela firmas y sella PDF si lleva QR."""
    serie = SerieOficio.objects.select_for_update().get(pk=oficio.serie_id)
    anio = oficio.fecha.year
    ultimo = (
        Oficio.objects.filter(serie=serie, anio=anio, consecutivo__isnull=False)
        .order_by("-consecutivo")
        .values_list("consecutivo", flat=True)
        .first()
    )
    consecutivo = (ultimo or 0) + 1
    oficio.serie = serie
    oficio.anio = anio
    oficio.consecutivo = consecutivo
    oficio.folio = f"{serie.prefijo}/{consecutivo:04d}/{anio}"
    if oficio.estado == Oficio.Estado.BORRADOR:
        oficio.estado = Oficio.Estado.EMITIDO
    oficio.emitido_en = timezone.now()
    if oficio.con_validacion and not oficio.codigo:
        oficio.codigo = _codigo_oficio_libre()
    oficio.save()

    _congelar_firmas_existentes(oficio)

    if oficio.con_validacion:
        oficio.huella = _sha256(payload_canonico_oficio(oficio))
        contenido_pdf = pdf.oficio_en_pdf(oficio)
        ArchivoPdfOficio.objects.update_or_create(
            oficio=oficio, defaults={"contenido": contenido_pdf}
        )
        oficio.huella_pdf = _sha256(contenido_pdf)
        oficio.sello_hmac = hmac_oficio(oficio)
        oficio.save(update_fields=["huella", "huella_pdf", "sello_hmac"])
    return oficio


@transaction.atomic
def crear_oficio(
    datos: dict, usuario, firmantes_data: list[dict] | None = None
) -> Oficio:
    """Crea un borrador sin folio o emite un oficio asignando folio atómico."""
    datos_copia = dict(datos)
    if firmantes_data is None:
        firmantes_data = datos_copia.pop("firmantes", None)
    else:
        datos_copia.pop("firmantes", None)

    fecha = datos_copia.get("fecha") or timezone.localdate()
    anio = fecha.year
    estado = datos_copia.get("estado") or Oficio.Estado.EMITIDO

    firmante = datos_copia.get("firmante")
    firmante_cargo = datos_copia.get("firmante_cargo", "")
    firmante_nombre = datos_copia.get("firmante_nombre", "")
    if firmante:
        firmante_cargo = firmante_cargo or firmante.cargo
        firmante_nombre = firmante_nombre or firmante.nombre

    oficio = Oficio.objects.create(
        **{
            **datos_copia,
            "anio": anio,
            "consecutivo": None,
            "folio": None,
            "fecha": fecha,
            "estado": Oficio.Estado.BORRADOR,
            "firmante_cargo": firmante_cargo,
            "firmante_nombre": firmante_nombre,
            "creado_por": usuario,
        }
    )
    sincronizar_firmantes(oficio, firmantes_data, congelar_firmas=False)

    if estado == Oficio.Estado.BORRADOR:
        return oficio

    oficio.estado = estado
    return _emitir_con_folio(oficio)


@transaction.atomic
def emitir_borrador(oficio: Oficio) -> Oficio:
    """Convierte un borrador en oficio emitido asignándole folio consecutivo."""
    if oficio.estado != Oficio.Estado.BORRADOR:
        raise ValueError("Este oficio ya fue emitido.")
    if not (oficio.destinatario or "").strip() or not (oficio.asunto or "").strip():
        raise ValueError("Completa el destinatario y el asunto antes de emitir.")
    return _emitir_con_folio(oficio)


@transaction.atomic
def duplicar_oficio(origen: Oficio, usuario) -> Oficio:
    """Crea un borrador nuevo copiando contenido y firmantes sin gastar folio."""
    hoy = timezone.localdate()
    copia = Oficio.objects.create(
        serie=origen.serie,
        tipo=origen.tipo,
        anio=hoy.year,
        consecutivo=None,
        folio=None,
        folio_externo="",
        fecha=hoy,
        lugar=origen.lugar,
        destinatario=origen.destinatario,
        cargo_destinatario=origen.cargo_destinatario,
        dependencia=origen.dependencia,
        asunto=origen.asunto,
        cuerpo=origen.cuerpo,
        con_copia=origen.con_copia,
        incluir_lema=origen.incluir_lema,
        con_validacion=origen.con_validacion,
        firmante=origen.firmante,
        firmante_cargo=origen.firmante_cargo,
        firmante_nombre=origen.firmante_nombre,
        estado=Oficio.Estado.BORRADOR,
        creado_por=usuario,
    )
    firmantes = [
        {
            "encabezado": f.encabezado,
            "puesto": f.puesto,
            "nombre": f.nombre,
            "cargo": f.cargo,
            "usar_firma_digital": f.usar_firma_digital,
        }
        for f in origen.firmantes.select_related("puesto").all()
    ]
    if firmantes:
        sincronizar_firmantes(copia, firmantes, congelar_firmas=False)
    else:
        sincronizar_firmantes(copia, None, congelar_firmas=False)
    return copia


def pdf_oficio(oficio: Oficio) -> bytes:
    """Devuelve el PDF congelado si existe (oficio con QR), o lo genera al vuelo."""
    if oficio.con_validacion and oficio.estado not in (
        Oficio.Estado.BORRADOR,
        Oficio.Estado.CANCELADO,
    ):
        archivo = ArchivoPdfOficio.objects.filter(oficio=oficio).first()
        if archivo:
            return bytes(archivo.contenido)
    return pdf.oficio_en_pdf(oficio)


def destinatarios_recientes(limite: int = 40) -> list[dict[str, str]]:
    """Lista destinatarios distintos usados recientemente para autocompletar."""
    vistos: set[tuple[str, str, str]] = set()
    resultado: list[dict[str, str]] = []
    qs = (
        Oficio.objects.exclude(destinatario="")
        .order_by("-creado", "-id")
        .values_list("destinatario", "cargo_destinatario", "dependencia")[:250]
    )
    for dest, cargo, dep in qs:
        clave = (dest.strip().lower(), cargo.strip().lower(), dep.strip().lower())
        if clave in vistos:
            continue
        vistos.add(clave)
        resultado.append(
            {
                "destinatario": dest.strip(),
                "cargo_destinatario": cargo.strip(),
                "dependencia": dep.strip(),
            }
        )
        if len(resultado) >= limite:
            break
    return resultado


def oficios_de(usuario) -> QuerySet[Oficio]:
    """Los que hizo; quien gestiona, todos."""
    if permisos_de(usuario).maneja_oficios:
        return Oficio.objects.all()
    return Oficio.objects.filter(creado_por=usuario)


def minutas_de(usuario) -> QuerySet[Minuta]:
    """Las que levantó, a las que está convocado o fue, o donde tiene un acuerdo."""
    if permisos_de(usuario).maneja_oficios:
        return Minuta.objects.all()
    suya = OuterRef("pk")
    return Minuta.objects.filter(
        Q(creada_por=usuario)
        | Exists(
            AsistenteMinuta.objects.filter(
                Q(fue=True)
                | Q(
                    minuta__estado__in=(
                        Minuta.Estado.CONVOCADA,
                        Minuta.Estado.CANCELADA,
                    )
                ),
                minuta=suya,
                empleado__expediente__iexact=usuario.get_username(),
            )
        )
        | Exists(Acuerdo.objects.filter(minuta=suya, responsable=usuario))
    )


def acuerdos_de(usuario) -> QuerySet[Acuerdo]:
    """Los de las minutas que puede ver."""
    if permisos_de(usuario).maneja_oficios:
        return Acuerdo.objects.all()
    return Acuerdo.objects.filter(minuta__in=minutas_de(usuario))


def minuta_en(pk: int, *estados: str) -> Minuta:
    """La misma, sin que nadie más la cambie mientras, si está en esos estados."""
    minuta = Minuta.objects.select_for_update().get(pk=pk)
    if minuta.estado not in estados:
        msg = f"La minuta {minuta.folio} está {minuta.get_estado_display().lower()}: "
        raise ValidationError({"detail": f"{msg}ya no se puede hacer eso."})
    return minuta


def _poner_asistentes(minuta: Minuta, asistentes: list[dict]) -> None:
    dijeron = dict(minuta.asistentes.values_list("empleado", "va"))
    minuta.asistentes.all().delete()
    AsistenteMinuta.objects.bulk_create(
        AsistenteMinuta(
            minuta=minuta,
            empleado=(e := a.get("empleado")),
            nombre=e.nombre if e else a["nombre"],
            va=dijeron.get(e.pk) if e else None,
            fue=a.get("fue", False),
        )
        for a in asistentes
    )


def _poner_puntos(minuta: Minuta, puntos: list[dict]) -> None:
    """Los que ya estaban conservan sus acuerdos."""
    habia = {p.pk: p for p in minuta.puntos.all()}
    for orden, datos in enumerate(puntos, start=1):
        punto = habia.pop(datos.get("id"), None) or PuntoMinuta(minuta=minuta)
        punto.orden = orden
        punto.titulo = datos["titulo"]
        punto.desarrollo = datos.get("desarrollo", "")
        punto.save()
    minuta.puntos.filter(pk__in=habia).delete()


def _escribir(minuta: Minuta, datos: dict) -> Minuta:
    datos = dict(datos)
    asistentes, puntos = datos.pop("asistentes", None), datos.pop("puntos", None)
    for campo, valor in datos.items():
        setattr(minuta, campo, valor)
    minuta.save()
    if asistentes is not None:
        _poner_asistentes(minuta, asistentes)
    if puntos is not None:
        _poner_puntos(minuta, puntos)
    return minuta


@transaction.atomic
def crear_minuta(datos: dict, usuario) -> Minuta:
    """Asigna el siguiente folio anual ``MIN-XXXX/YYYY``."""
    fecha = datos.get("fecha") or timezone.localdate()
    anio = fecha.year
    # Quien llega al mismo tiempo espera: dos minutas nunca llevan el mismo folio.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [f"MIN-{anio}"])
    ultimo = Minuta.objects.filter(anio=anio).order_by("-consecutivo").first()
    consecutivo = (ultimo.consecutivo if ultimo else 0) + 1
    minuta = Minuta(
        anio=anio,
        consecutivo=consecutivo,
        folio=f"MIN-{consecutivo:04d}/{anio}",
        creada_por=usuario,
    )
    return _escribir(minuta, {**datos, "fecha": fecha})


@transaction.atomic
def cambiar_minuta(minuta: Minuta, datos: dict) -> Minuta:
    """Solo antes de aprobarla. Si cambia el día o la hora, se vuelve a preguntar."""
    minuta = minuta_en(minuta.pk, Minuta.Estado.CONVOCADA, Minuta.Estado.BORRADOR)
    antes = minuta.fecha, minuta.hora_inicio, minuta.hora_fin
    _escribir(minuta, datos)
    if antes != (minuta.fecha, minuta.hora_inicio, minuta.hora_fin):
        minuta.asistentes.update(va=None)
    return minuta


@transaction.atomic
def contestar_minuta(minuta: Minuta, usuario, va: bool) -> None:  # noqa: FBT001
    """Dice si va; puede cambiar de opinión hasta ese día."""
    minuta = minuta_en(minuta.pk, Minuta.Estado.CONVOCADA)
    if minuta.fecha < timezone.localdate():
        raise ValidationError({"detail": "Esa junta ya pasó."})
    suyo = {"empleado__expediente__iexact": usuario.get_username()}
    if not minuta.asistentes.filter(**suyo).update(va=va):
        raise ValidationError({"detail": "No estás en la lista de esa junta."})


@transaction.atomic
def levantar_minuta(minuta: Minuta) -> None:
    """Empieza la minuta de una junta convocada; llegan marcados los que iban a ir."""
    minuta = minuta_en(minuta.pk, Minuta.Estado.CONVOCADA)
    if minuta.fecha > timezone.localdate():
        msg = "La minuta se empieza el día de la junta o después."
        raise ValidationError({"detail": msg})
    minuta.estado = Minuta.Estado.BORRADOR
    minuta.save(update_fields=["estado", "actualizada"])
    minuta.asistentes.filter(va=True).update(fue=True)


@transaction.atomic
def aprobar_minuta(minuta: Minuta, usuario) -> None:
    """La cierra: después solo se mueve el avance de sus acuerdos."""
    minuta = minuta_en(minuta.pk, Minuta.Estado.BORRADOR)
    minuta.estado = Minuta.Estado.APROBADA
    minuta.aprobada_por = usuario
    minuta.aprobada_en = timezone.now()
    minuta.save()


@transaction.atomic
def cancelar_minuta(minuta: Minuta, usuario) -> None:
    """Queda guardada con su número; lo que dejó pendiente ya no se pide."""
    minuta = Minuta.objects.select_for_update().get(pk=minuta.pk)
    minuta.estado = Minuta.Estado.CANCELADA
    minuta.save(update_fields=["estado", "actualizada"])
    minuta.acuerdos.filter(estado__in=Acuerdo.ABIERTOS).update(
        estado=Acuerdo.Estado.CANCELADO, actualizado_por=usuario
    )


def pendientes_de_antes(minuta: Minuta) -> QuerySet[Acuerdo]:
    """Lo abierto de la que continúa y de las anteriores del mismo tipo.

    De una academia, solo lo suyo.
    """
    antes = Q(minuta__fecha__lt=minuta.fecha) | Q(
        minuta__fecha=minuta.fecha, minuta__lt=minuta.pk
    )
    parecidas = Q(minuta__tipo=minuta.tipo)
    if minuta.tipo == Minuta.Tipo.ACADEMIA:
        parecidas &= Q(minuta__titulo=minuta.titulo)
    if minuta.continua_de_id:
        parecidas |= Q(minuta=minuta.continua_de_id)
    suyos = Acuerdo.objects.filter(antes, parecidas, estado__in=Acuerdo.ABIERTOS)
    return suyos.select_related("minuta", "responsable")


def _de_que_trata(minuta: Minuta) -> str:
    """Lo que necesita saber quien va: asunto, puntos, qué llevar y de cuál viene."""
    renglones = [minuta.asunto, *(f"• {p.titulo}" for p in minuta.puntos.all())]
    if minuta.comentarios:
        renglones.append(f"Comentarios: {minuta.comentarios}")
    if minuta.continua_de:
        renglones.append(f"Es continuación de: {minuta.continua_de}")
    return "\n".join(r for r in renglones if r)


def proximas_juntas(usuario) -> list[dict]:
    """Las que le tocan de hoy en adelante, como las reuniones de academia."""
    suyas = AsistenteMinuta.objects.filter(
        empleado__expediente__iexact=usuario.get_username(),
        minuta__fecha__gte=timezone.localdate(),
        minuta__estado__in=(Minuta.Estado.CONVOCADA, Minuta.Estado.CANCELADA),
        minuta__hora_inicio__isnull=False,
        minuta__hora_fin__isnull=False,
    ).select_related("minuta__continua_de")
    return [
        {
            "id": a.minuta_id,
            "academia": a.minuta.titulo,
            "fecha": a.minuta.fecha,
            "desde": f"{a.minuta.hora_inicio:%H:%M}",
            "hasta": f"{a.minuta.hora_fin:%H:%M}",
            "lugar": a.minuta.lugar,
            "asunto": _de_que_trata(a.minuta),
            "cancelada": a.minuta.estado == Minuta.Estado.CANCELADA,
            "folio": "",
            "voy": a.va,
        }
        for a in suyas.prefetch_related("minuta__puntos").order_by(
            "minuta__fecha", "minuta__hora_inicio"
        )
    ]


def resumen_modulo(usuario) -> dict:
    """Indicadores rápidos para pantallas del módulo e Inicio."""
    hoy = timezone.localdate()
    anio = hoy.year
    abiertos = acuerdos_de(usuario).filter(estado__in=Acuerdo.ABIERTOS)
    mios = abiertos.filter(responsable=usuario)
    return {
        "anio": anio,
        "borradores": oficios_de(usuario).filter(estado=Oficio.Estado.BORRADOR).count(),
        "oficios_anio": oficios_de(usuario)
        .filter(anio=anio)
        .exclude(estado__in=(Oficio.Estado.BORRADOR, Oficio.Estado.CANCELADO))
        .count(),
        "oficios_pendientes_respuesta": oficios_de(usuario)
        .filter(
            estado__in=(Oficio.Estado.EMITIDO, Oficio.Estado.ENVIADO),
            fecha_limite__isnull=False,
        )
        .count(),
        "minutas_anio": minutas_de(usuario)
        .filter(anio=anio, estado__in=(Minuta.Estado.BORRADOR, Minuta.Estado.APROBADA))
        .count(),
        "acuerdos_pendientes": abiertos.count(),
        "acuerdos_vencidos": abiertos.filter(fecha_limite__lt=hoy).count(),
        "mis_acuerdos_pendientes": mios.count(),
        "mis_acuerdos_vencidos": mios.filter(fecha_limite__lt=hoy).count(),
    }
