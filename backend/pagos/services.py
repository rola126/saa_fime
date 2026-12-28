"""Hacer fichas, validar que se pagaron y anular lo que se validó por error.

Validar no es conciliar: aquí una persona revisa el ticket o la transferencia; que el
depósito esté en la cuenta del banco se ve aparte, en ``conciliacion.py``. Lo que no se
puede hacer sale como ``ValidationError``, junto a su campo.
"""

import re
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from itertools import groupby

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.serializers import ValidationError

from constancias.models import Alumno, Documento, permisos_de
from constancias.periodos import habiles_despues

from .models import (
    Deposito,
    Ficha,
    FotoTicket,
    Pago,
    ReciboOficial,
    Renglon,
    Tercero,
    TipoPersona,
)
from .referencia import generar

MAXIMO_PENDIENTES = 2
MAXIMO_FOTOS = 4  # las dos caras, y volver a tomarlas
MONTO_MAXIMO = Decimal("999999.99")  # lo que cabe en la ficha
VIGENCIA = timedelta(hours=72)
DIAS_HABILES_INSCRIPCION = 5


def fin_de(dia: date) -> datetime:
    """Todavía ese día se puede pagar."""
    return timezone.make_aware(datetime.combine(dia, time(23, 59, 59)))


def vencimiento(creada: datetime, es_inscripcion: bool) -> datetime:
    """72 horas, o el final del quinto día hábil si es inscripción."""
    if not es_inscripcion:
        return creada + VIGENCIA
    dia = habiles_despues(timezone.localdate(creada), DIAS_HABILES_INSCRIPCION)
    return fin_de(dia)


@transaction.atomic
def crear_ficha(
    usuario,
    *,
    tipo: str,
    renglones: list[dict],
    alumno: Alumno | None = None,
    cliente: str = "",
) -> Ficha:
    """La hace con el siguiente consecutivo; una referencia nunca se reutiliza.

    Cobra uno o varios ``renglones`` (``concepto`` y ``cantidad``) al precio de hoy; los
    de un ``adeudo``, a lo que se cargó. Es de un alumno o de un ``cliente`` sin
    matrícula, que se registra si es nuevo.
    """
    renglones = [{"precio": r["concepto"].precio, **r} for r in renglones]
    tercero = None
    if alumno is None:
        tercero, _ = Tercero.objects.get_or_create(
            nombre__iexact=cliente, defaults={"nombre": cliente}
        )
    elif not re.fullmatch(r"[0-9]{1,8}", alumno.matricula):
        msg = (
            f"La matrícula {alumno.matricula} no cabe en el número de ficha: solo "
            "admite hasta 8 números."
        )
        raise ValidationError({"matricula": msg})
    # Dos peticiones de la misma persona esperan su turno para contar y numerar.
    quien = alumno or tercero
    type(quien).objects.select_for_update().get(pk=quien.pk)
    ahora = timezone.now()
    monto = sum(r["cantidad"] * r["precio"] for r in renglones)
    if monto > MONTO_MAXIMO:
        msg = f"El total pasa de ${MONTO_MAXIMO:,}: haz varias fichas."
        raise ValidationError({"renglones": msg})
    if alumno:  # una empresa sí puede tener más: una por cada persona que manda
        pendientes = Ficha.objects.filter(alumno=alumno, vence__gt=ahora).exclude(
            pagos__in=Pago.objects.filter(anulado=None)
        )
        for r in (r for r in renglones if "adeudo" not in r):
            suyas = pendientes.filter(renglones__concepto=r["concepto"])
            if suyas.count() >= MAXIMO_PENDIENTES:
                msg = (
                    f"Ya tiene {MAXIMO_PENDIENTES} fichas de {r['concepto']} por "
                    "pagar. Puede usar una de esas."
                )
                raise ValidationError({"renglones": msg})
    numero = alumno.matricula if alumno else str(tercero.pk)
    # El número lleva la clave de lo primero que cobra.
    clave = renglones[0]["concepto"].clave
    datos = (timezone.localdate(ahora).year, clave, numero)
    ultima = (
        Ficha.objects.filter(referencia__startswith=generar(*datos, 1)[:12])
        .order_by("-referencia")
        .values_list("referencia", flat=True)
        .first()
    )
    consecutivo = int(ultima[12:14]) + 1 if ultima else 1
    if consecutivo > 99:
        msg = "Ya se hicieron 99 fichas de este concepto en el año: es el máximo."
        raise ValidationError({"renglones": msg})
    ficha = Ficha.objects.create(
        alumno=alumno,
        tercero=tercero,
        tipo=tipo,
        referencia=generar(*datos, consecutivo),
        monto=monto,
        creada=ahora,
        vence=vencimiento(ahora, any(r["concepto"].es_inscripcion for r in renglones)),
        creada_por=usuario,
    )
    Renglon.objects.bulk_create(Renglon(ficha=ficha, **r) for r in renglones)
    return ficha


def anotar_aviso(
    ficha: Ficha, avisada: bool, folio: str = "", fecha: date | None = None
) -> None:
    """El alumno dijo que ya transfirió (o fue un error). No da nada por pagado."""
    if ficha.pago:
        raise ValidationError({"detail": "Esta ficha ya estaba pagada."})
    ficha.avisada = timezone.now() if avisada else None
    ficha.folio_ticket = folio if avisada else ""
    ficha.fecha_ticket = fecha if avisada else None
    ficha.rechazo = ""
    ficha.save(update_fields=["avisada", "folio_ticket", "fecha_ticket", "rechazo"])


@transaction.atomic
def rechazar_aviso(ficha: Ficha, motivo: str) -> None:
    """No se pudo validar: se le dice por qué, y puede avisar otra vez."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    if not ficha.avisada:
        raise ValidationError({"detail": "Esta ficha no tiene un aviso que rechazar."})
    anotar_aviso(ficha, False)
    ficha.rechazo = motivo
    ficha.save(update_fields=["rechazo"])


@transaction.atomic
def avisar_alumno(
    ficha: Ficha, *, folio: str, fecha: date, fotos: list[bytes] = ()
) -> None:
    """El alumno avisa desde su celular: por SPEI, o con su ticket. Una sola vez."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    if ficha.avisada:
        raise ValidationError({"detail": "Ya habías avisado: lo estamos revisando."})
    anotar_aviso(ficha, True, folio, fecha)
    ficha.fotos.all().delete()  # las de un aviso rechazado: estas las reemplazan
    for foto in fotos:
        agregar_foto(ficha, foto)


@transaction.atomic
def revisar_ficha(ficha: Ficha, objecion: str) -> None:
    """Quien paga dice que está bien lo que le cargaron, o qué está mal."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    if ficha.situacion != "por_pagar":
        msg = "Ya no se puede: tu ficha venció, está pagada o ya avisaste que pagaste."
        raise ValidationError({"detail": msg})
    ficha.revisada = timezone.now()
    ficha.objecion = objecion
    ficha.save(update_fields=["revisada", "objecion"])


@transaction.atomic
def agregar_foto(ficha: Ficha, foto: bytes) -> None:
    """Guarda una cara del ticket; si falta el pago, queda por rastrear."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    if ficha.fotos.count() >= MAXIMO_FOTOS:
        msg = f"Ya tiene {MAXIMO_FOTOS} fotos: quita una para subir otra."
        raise ValidationError({"foto": msg})
    FotoTicket.objects.create(ficha=ficha, imagen=foto)
    if not ficha.pago and not ficha.avisada:
        anotar_aviso(ficha, True)


def quitar_foto(foto: FotoTicket) -> None:
    """Quita una foto equivocada; las de un pago confirmado son su comprobante."""
    if foto.ficha.pago:
        msg = "Es el comprobante de un pago confirmado: ya no se quita."
        raise ValidationError({"detail": msg})
    foto.delete()


def _diferencias(ficha: Ficha, fecha: date, monto: Decimal) -> list[str]:
    diferencias = []
    # Solo se conoce el día del depósito: el del vencimiento todavía cuenta.
    if fecha > timezone.localdate(ficha.vence):
        diferencias.append("se pagó después del vencimiento")
    if monto != ficha.monto:
        diferencias.append(f"la ficha es de ${ficha.monto:,.2f}")
    cobra = ficha.renglones.exclude(adeudo=None).select_related("adeudo__concepto")
    for r in cobra:
        if r.adeudo.cancelado:
            diferencias.append(f"«{r.adeudo}» se canceló")
        elif r.precio > r.adeudo.saldo:
            como = "ya estaba pagado con otra ficha"
            if r.adeudo.saldo > 0:
                como = f"ya solo debe ${r.adeudo.saldo:,.2f}"
            diferencias.append(f"«{r.adeudo}» {como}")
    return diferencias


def _abonar(ficha: Ficha, de_mas: Decimal) -> None:
    """Lo que depositó de más o de menos se nota en lo que acepta parcialidades.

    Así, a su adeudo se le descuenta lo que de verdad pagó, y lo que falte lo debe.
    """
    for r in ficha.renglones.select_related("concepto", "adeudo"):
        if de_mas and r.en_parcialidades:
            tope = max(r.adeudo.saldo, r.precio)
            r.cubre = min(max(r.precio + de_mas, Decimal(0)), tope)
            r.save(update_fields=["cubre"])
            de_mas -= r.cubre - r.precio


def documentos_para(ficha: Ficha, usuario):
    """Los «No pagados» de ese alumno que esa persona ve y ninguna otra ficha cobra."""
    if ficha.alumno is None:  # los que no son de un alumno son del personal
        return Documento.objects.none()
    libres = Q(ficha=None) | Q(ficha__vence__lte=timezone.now(), ficha__avisada=None)
    documentos = Documento.objects.filter(
        libres,
        alumno=ficha.alumno_id,
        cancelado=False,
        estado_pago=Documento.Pago.PENDIENTE,
    )
    return permisos_de(usuario).filtrar(documentos, usuario).select_related("tipo")


def _liberar(ficha: Ficha) -> None:
    """Con la ficha pagada, su documento también: su recibo es la referencia."""
    Documento.objects.filter(
        ficha=ficha, cancelado=False, estado_pago=Documento.Pago.PENDIENTE
    ).update(estado_pago=Documento.Pago.PAGADO, recibo=ficha.referencia)


def _reponer(cancelado: Documento | None, documento: Documento) -> None:
    """Si el cancelado lo pidió en línea, ahí también queda el que lo reemplaza."""
    pedido = getattr(cancelado, "solicitud", None)
    if (
        pedido
        and cancelado.cancelado
        and cancelado.tipo_id == documento.tipo_id
        and not hasattr(documento, "solicitud")
    ):
        pedido.documento = documento
        pedido.save(update_fields=["documento"])


@transaction.atomic
def enlazar_documento(ficha: Ficha, documento: Documento | None) -> None:
    """Dice qué documento se entrega con esta ficha; ``None`` lo suelta."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    if ficha.pago and ficha.documento and not ficha.documento.cancelado:
        msg = "Ya se liberó con este pago. Si está mal, cancélalo en Trámites."
        raise ValidationError({"detail": msg})
    if documento:  # el de una ficha vencida pasa a la nueva
        Ficha.objects.filter(documento=documento).update(documento=None)
        _reponer(ficha.documento, documento)
    ficha.documento = documento
    ficha.save(update_fields=["documento"])
    if ficha.pago:
        _liberar(ficha)


@transaction.atomic
def enlazar_con_su_ficha(documento: Documento) -> None:
    """Se hizo con el número de una ficha pagada como recibo: se entrega con ella."""
    suya = getattr(documento, "ficha", None)
    if (
        documento.alumno_id is None
        or not documento.pdf_disponible
        or (suya and suya.pago)  # el que ya se entrega con otro pago ahí se queda
    ):
        return
    ficha = (
        Ficha.objects.select_for_update()
        .filter(alumno=documento.alumno_id, referencia=documento.recibo)
        .first()
    )
    falta = ficha and (ficha.documento is None or ficha.documento.cancelado)
    if falta and ficha.pago:
        enlazar_documento(ficha, documento)


@transaction.atomic
def anotar_entrega(ficha: Ficha, usuario, *, entregada: bool, nota: str) -> None:
    """Se le dio algo que no se hizo en Trámites, o se anotó por error."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    if entregada and not ficha.por_entregar:
        msg = "Con esta ficha ya no falta entregar nada."
        raise ValidationError({"detail": msg})
    ficha.entregada = timezone.now() if entregada else None
    ficha.entregada_por = usuario if entregada else None
    ficha.nota_de_entrega = nota if entregada else ""
    ficha.save(update_fields=["entregada", "entregada_por", "nota_de_entrega"])


@transaction.atomic
def confirmar_pago(
    ficha: Ficha, usuario, *, fecha: date, monto: Decimal, clave: str, motivo: str
) -> Pago:
    """Da la ficha por pagada, una sola vez, y registra quién lo hizo."""
    # Si dos personas confirman a la vez, la segunda espera y ve la ficha ya pagada.
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    if ficha.pago:
        raise ValidationError({"detail": "Esta ficha ya estaba pagada."})
    diferencias = _diferencias(ficha, fecha, monto)
    if diferencias and not motivo:
        msg = f"No cuadra: {' y '.join(diferencias)}. Escribe por qué se acepta."
        raise ValidationError({"motivo": msg})
    _abonar(ficha, monto - ficha.monto)
    try:
        with transaction.atomic():
            pago = Pago.objects.create(
                ficha=ficha,
                fecha=fecha,
                monto=monto,
                clave=clave,
                # Si todo cuadra no hay nada que explicar.
                motivo=motivo if diferencias else "",
                confirmado_por=usuario,
            )
    except IntegrityError as error:
        usado = Pago.objects.filter(fecha=fecha, clave=clave, anulado=None).first()
        if usado is None:
            raise
        msg = f"Ese depósito ya se usó para la ficha {usado.ficha}."
        raise ValidationError({"clave": msg}) from error
    _liberar(ficha)
    return pago


@transaction.atomic
def anular_pago(ficha: Ficha, usuario, *, pago: int, motivo: str) -> None:
    """Anula una confirmación equivocada y conserva su registro."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    # Lo que ya se cotejó con el banco no lo cambia quien cobra.
    conciliado = Deposito.objects.filter(pago=pago, pago__ficha=ficha).exists()
    if conciliado and not permisos_de(usuario).concilia_pagos:
        msg = "Ya está conciliado: antes, quien concilia tiene que deshacerlo."
        raise PermissionDenied(msg)
    # Se anula la que se vio en pantalla, no otra que llegó después.
    if not ficha.pagos.filter(pk=pago, anulado=None).update(
        motivo_anulacion=motivo, anulado_por=usuario, anulado=timezone.now()
    ):
        msg = "Esta ficha cambió mientras la veías. Ciérrala y vuelve a abrirla."
        raise ValidationError({"detail": msg})
    ficha.renglones.update(cubre=None)
    # Lo creado por conciliación manual directa se elimina; lo del banco queda libre.
    Deposito.objects.filter(pago=pago, archivo="manual-directo").delete()
    Deposito.objects.filter(pago=pago).update(
        pago=None, conciliado=None, conciliado_por=None
    )
    # Sus documentos dejan de entregarse, si los pagó esta ficha y no otra cosa.
    if ficha.alumno_id:
        Documento.objects.filter(
            Q(ficha=ficha) | Q(ficha=None),
            alumno=ficha.alumno_id,
            recibo=ficha.referencia,
        ).update(estado_pago=Documento.Pago.PENDIENTE, recibo="")


def recibos_de(ficha: Ficha):
    """El recibo oficial de su pago vigente, si ya se guardó."""
    return ReciboOficial.objects.filter(pago__ficha=ficha, pago__anulado=None)


@transaction.atomic
def guardar_recibo(
    ficha: Ficha, usuario, *, folio: str, pdf: bytes | None = None
) -> None:
    """Guarda el recibo oficial del pago, o lo corrige; sin PDF nuevo, queda el suyo."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    if not ficha.pago:
        msg = "Primero valida el pago: el recibo es de un pago."
        raise ValidationError({"detail": msg})
    # shortcut: dos personas a la vez podrían repetirlo; candado en la base si pasa.
    usado = (
        ReciboOficial.objects.filter(folio__iexact=folio, pago__anulado=None)
        .exclude(pago=ficha.pago)
        .select_related("pago__ficha")
        .defer("pdf")
        .first()
    )
    if usado:
        msg = f"Ese recibo ya está en la ficha {usado.pago.ficha}."
        raise ValidationError({"folio": msg})
    datos = {"folio": folio, "guardado_por": usuario, "guardado": timezone.now()}
    if pdf:
        datos["pdf"] = pdf
    ReciboOficial.objects.update_or_create(pago=ficha.pago, defaults=datos)


def _por_concepto(pagos) -> list:
    """Cuánto le toca a cada concepto; lo pagado de más o de menos va en el primero."""
    # shortcut: trae los pagos del periodo; sumar en la base si son decenas de miles.
    filas = defaultdict(Counter)
    for pago in pagos.select_related("ficha").prefetch_related(
        "ficha__renglones__concepto"
    ):
        lado = "conciliado" if pago.en_banco else "validado"
        diferencia = pago.monto - pago.ficha.monto
        for r in pago.ficha.renglones.all():
            filas[r.concepto][f"{lado}s"] += 1
            filas[r.concepto][lado] += r.importe + diferencia
            diferencia = 0
    return sorted(filas.items(), key=lambda f: f[0].nombre)


def corte(desde: date | None = None, hasta: date | None = None) -> dict:
    """Lo cobrado entre esos días de depósito (inclusive), sin lo anulado.

    Lo conciliado (su depósito está en el banco) y lo que solo se validó nunca se suman
    juntos. Va por concepto, por quién pagó, y por mes con sus días.
    """
    # El día de lo conciliado es el del banco, para compararlo con el estado de cuenta.
    pagos = Pago.objects.filter(anulado=None).order_by()
    pagos = pagos.annotate(dia=Coalesce("deposito__fecha", "fecha"))
    if desde:
        pagos = pagos.filter(dia__gte=desde)
    if hasta:
        pagos = pagos.filter(dia__lte=hasta)
    en_banco = Q(deposito__isnull=False)
    cuenta = {
        "conciliados": Count("pk", filter=en_banco),
        "conciliado": Sum("monto", filter=en_banco, default=Decimal(0)),
        "validados": Count("pk", filter=~en_banco),
        "validado": Sum("monto", filter=~en_banco, default=Decimal(0)),
    }

    def suma(filas) -> dict:
        """Cuántos y cuánto de cada lado, con el monto como lo manda el resto."""
        return {
            lado: {
                "pagos": sum(f[f"{lado}s"] for f in filas),
                "total": f"{sum((f[lado] for f in filas), Decimal(0)):.2f}",
            }
            for lado in ("conciliado", "validado")
        }

    dias = list(pagos.values("dia").annotate(**cuenta).order_by("-dia"))
    tipos = pagos.values("ficha__tipo").annotate(**cuenta).order_by("ficha__tipo")
    meses = [
        (mes, list(filas))
        for mes, filas in groupby(dias, key=lambda d: d["dia"].replace(day=1))
    ]
    return {
        **suma(dias),
        "por_concepto": [
            {"id": c.pk, "nombre": c.nombre, **suma([fila])}
            for c, fila in _por_concepto(pagos.annotate(en_banco=en_banco))
        ],
        "por_tipo": [
            {
                "id": t["ficha__tipo"],
                "nombre": f"{TipoPersona(t['ficha__tipo']).label}s",
                **suma([t]),
            }
            for t in tipos
        ],
        "por_mes": [
            {
                "mes": mes,
                **suma(filas),
                "dias": [{"fecha": d["dia"], **suma([d])} for d in filas],
            }
            for mes, filas in meses
        ],
    }
