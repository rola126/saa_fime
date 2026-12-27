"""Pedir una compra, hacer su orden y moverla hasta que llega y se paga.

Lo que no se puede hacer sale como ``ValidationError``, junto a su campo.
"""

from datetime import date, datetime
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.serializers import ValidationError

from constancias.models import permisos_de
from mantenimiento import insumos
from pagos.models import Concepto, Tercero

from . import cfdi, conciliacion
from .models import (
    HOLGURA,
    Complemento,
    Egreso,
    Factura,
    Foto,
    Orden,
    Recepcion,
    Recibido,
    Renglon,
    Requerido,
    Requisicion,
)

YA_AUTORIZADA = ("autorizada", "pedida", "parcial", "recibida")
# Lo que no cambia si un pago se reparte entre dos facturas.
DEL_MISMO_PAGO = (
    "fecha",
    "medio",
    "clave",
    "motivo",
    "pagado_por",
    "registrado",
    "salida",
)


def _proveedor(nombre: str) -> Tercero:
    """El de ese nombre; se registra la primera vez."""
    proveedor, _ = Tercero.objects.get_or_create(
        nombre__iexact=nombre, defaults={"nombre": nombre}
    )
    if not proveedor.es_proveedor:  # nuevo, o hasta hoy solo era cliente
        proveedor.es_proveedor = True
        proveedor.save(update_fields=["es_proveedor"])
    return proveedor


def producto_para_comprar(
    nombre: str, unidad: str, numero: str = "", campo: str = "renglones"
) -> Concepto:
    """El de ese nombre; se agrega al catálogo la primera vez, solo para comprar.

    ``numero`` es el nuestro: si ya tenía, se queda el del catálogo. ``campo`` es en
    cuál se escribió, para que el error salga ahí.
    """
    iguales = Concepto.objects.filter(nombre__iexact=nombre)
    producto = iguales.order_by("-se_compra", "id").first()
    if producto is None:
        producto = Concepto(nombre=nombre, unidad=unidad, se_compra=True, activo=False)
    if not producto.se_compra:
        msg = (
            f"«{producto}» no está marcado para comprar. El administrador lo cambia en "
            "Productos y servicios."
        )
        raise ValidationError({campo: msg})
    if numero and not producto.numero:
        if otro := Concepto.objects.filter(numero__iexact=numero).first():
            msg = f"El número de parte {numero} ya es de «{otro}»."
            raise ValidationError({campo: msg})
        producto.numero = numero
    producto.save()
    return producto


def _comprobar_dia(fecha: date, desde: date, paso: str) -> None:
    """Entre el paso anterior y hoy."""
    if not desde <= fecha <= timezone.localdate():
        msg = f"Tiene que ser entre el día en que se {paso} y hoy."
        raise ValidationError({"fecha": msg})


def _apartar(orden: Orden, *situaciones: str) -> Orden:
    """La misma, apartada para que no la muevan dos personas a la vez."""
    orden = Orden.objects.select_for_update().get(pk=orden.pk)
    if orden.situacion not in situaciones:
        msg = "Ya cambió de situación. Ciérrala y vuelve a abrirla."
        raise ValidationError({"detail": msg})
    return orden


@transaction.atomic
def solicitar(usuario, *, motivo: str, renglones: list[dict]) -> Requisicion:
    """Pide que se compre algo; de ahí se hace su orden."""
    requisicion = Requisicion.objects.create(creada_por=usuario, motivo=motivo)
    for r in renglones:
        Requerido.objects.create(requisicion=requisicion, **r)
    return requisicion


@transaction.atomic
def descartar(requisicion: Requisicion, usuario, motivo: str) -> None:
    """Lo que todavía no está en una orden ya no se compra; lo demás sigue."""
    suyos = requisicion.renglones.select_for_update()
    faltan = [r.pk for r in suyos if r.situacion == "por_atender"]
    if not faltan:
        msg = "Todo ya está en una orden. Ciérrala y vuelve a abrirla."
        raise ValidationError({"detail": msg})
    requisicion.renglones.filter(pk__in=faltan).update(
        motivo=motivo, descarto=usuario, descartado=timezone.now()
    )


def _comprobar_pedidos(renglones: list[dict]) -> None:
    """Lo que alguien pidió se compra una sola vez."""
    claves = [r["requerido"].pk for r in renglones if r["requerido"]]
    # Apartados: dos personas no hacen la orden de lo mismo a la vez.
    pedidos = list(Requerido.objects.select_for_update().filter(pk__in=claves))
    if len(pedidos) < len(claves) or any(p.situacion != "por_atender" for p in pedidos):
        msg = (
            "Algo de lo que se pidió ya está en otra orden o ya no se va a comprar. "
            "Abre otra vez la solicitud."
        )
        raise ValidationError({"renglones": msg})


@transaction.atomic
def guardar(
    usuario,
    *,
    proveedor: str,
    renglones: list[dict],
    iva: int,
    notas: str = "",
    orden: Orden | None = None,
) -> Orden:
    """La hace o la cambia; autorizada ya no se mueve."""
    if orden:
        orden = _apartar(orden, "por_autorizar")
        orden.renglones.all().delete()
        orden.cambiada_por = usuario
    else:
        orden = Orden(creada_por=usuario)
    orden.proveedor = _proveedor(proveedor)
    orden.iva, orden.notas = iva, notas
    orden.save()
    _comprobar_pedidos(renglones)
    for r in renglones:
        producto = producto_para_comprar(r["nombre"], r["unidad"], r["numero"])
        datos = {**r, "numero": producto.numero}
        Renglon.objects.create(orden=orden, producto=producto, **datos)
    return orden


def _comprobar_que_no_es_suya(orden: Orden, usuario) -> None:
    """Nadie autoriza su propia compra, salvo el administrador."""
    pidieron = orden.renglones.values_list(
        "requerido__requisicion__creada_por", flat=True
    )
    suya = {orden.creada_por_id, orden.cambiada_por_id, *pidieron}
    if not usuario.is_staff and usuario.pk in suya:
        msg = (
            "Tú la hiciste, la cambiaste o la pediste: la autoriza otra persona con "
            "ese permiso, o el administrador."
        )
        raise PermissionDenied(msg)


@transaction.atomic
def autorizar(orden: Orden, usuario, vista: datetime) -> None:
    """Una sola autorización vale para pedirla y para pagarla, hasta su total.

    Se autoriza la que se vio: si alguien la cambió después, se avisa.
    """
    orden = _apartar(orden, "por_autorizar")
    if orden.cambiada != vista:
        msg = "Alguien la cambió mientras la veías. Ábrela otra vez y revísala."
        raise ValidationError({"detail": msg})
    _comprobar_que_no_es_suya(orden, usuario)
    orden.autorizada, orden.autorizada_por = timezone.now(), usuario
    orden.save()


@transaction.atomic
def pedir(
    orden: Orden, usuario, *, fecha: date, medio: str, pedido_proveedor: str = ""
) -> None:
    """Ya se le pidió al proveedor. Otra vez corrige: su número suele llegar después."""
    orden = _apartar(orden, "autorizada", "pedida")
    _comprobar_dia(fecha, timezone.localdate(orden.autorizada), "autorizó")
    orden.pedida, orden.pedida_por = fecha, usuario
    orden.medio, orden.pedido_proveedor = medio, pedido_proveedor
    orden.save()


def _comprobar_quien_recibe(renglones: list[Renglon], usuario) -> None:
    """Lo que alguien pidió lo confirma esa persona; si no está, quien autoriza."""
    permisos = permisos_de(usuario)
    if permisos.autoriza_compras:
        return
    for r in renglones:
        if r.requerido is None:
            if not permisos.maneja_compras:
                msg = f"«{r.nombre}» lo confirma quien maneja las compras."
                raise PermissionDenied(msg)
        elif (pidio := r.requerido.requisicion.creada_por) != usuario:
            raise PermissionDenied(f"«{r.nombre}» lo confirma quien lo pidió: {pidio}.")


@transaction.atomic
def recibir(
    orden: Orden,
    usuario,
    *,
    renglones: list[dict],
    fecha: date,
    remision: str = "",
    notas: str = "",
    cerrar: bool = False,
    fotos: list[bytes] = (),
) -> None:
    """Llegó todo o una parte. Con ``cerrar``, lo que falte ya no se espera."""
    orden = _apartar(orden, "pedida", "parcial")
    _comprobar_dia(fecha, orden.pedida, "pidió")
    llego = {r["id"]: r["cantidad"] for r in renglones if r["cantidad"]}
    falta = {r: r.cantidad - r.recibido for r in orden.renglones.all()}
    de_mas = [r.nombre for r, n in falta.items() if llego.get(r.pk, 0) > n]
    if de_mas or llego.keys() - {r.pk for r in falta}:
        msg = f"Es más de lo que falta por llegar: {', '.join(de_mas)}."
        raise ValidationError({"renglones": msg})
    if not llego and not (cerrar and orden.situacion == "parcial"):
        msg = "Escribe cuánto llegó. Si no va a llegar nada, cancela la orden."
        raise ValidationError({"renglones": msg})
    _comprobar_quien_recibe([r for r in falta if r.pk in llego], usuario)
    completa = all(llego.get(r.pk, 0) == n for r, n in falta.items())
    if cerrar and not completa and not notas:
        msg = "Escribe por qué ya no va a llegar lo demás."
        raise ValidationError({"notas": msg})
    recepcion = Recepcion.objects.create(
        orden=orden, fecha=fecha, remision=remision, notas=notas, recibio=usuario
    )
    Foto.objects.bulk_create(Foto(recepcion=recepcion, archivo=f) for f in fotos)
    recibidos = Recibido.objects.bulk_create(
        Recibido(recepcion=recepcion, renglon=r, cantidad=llego[r.pk])
        for r in falta
        if r.pk in llego
    )
    insumos.de_una_compra(recibidos, usuario)
    if completa or cerrar:
        orden.recibida = fecha
        orden.save()


@transaction.atomic
def deshacer(orden: Orden) -> None:
    """Quita la última entrega, si se anotó mal; queda en la bitácora."""
    orden = _apartar(orden, "parcial", "recibida")
    if ultima := orden.recepciones.last():
        ultima.delete()
    orden.recibida = None
    orden.save()


@transaction.atomic
def cancelar(orden: Orden, usuario, motivo: str) -> None:
    """Ya no se compra, y por qué. Si ya llegó algo, no se cancela: se cierra."""
    orden = _apartar(orden, "por_autorizar", "autorizada", "pedida")
    if orden.vigentes:
        msg = "Ya tiene una factura guardada. Primero anúlala."
        raise ValidationError({"detail": msg})
    if orden.pagado:
        msg = "Ya tiene un pago registrado. Primero anúlalo."
        raise ValidationError({"detail": msg})
    orden.cancelada, orden.cancelada_por = timezone.now(), usuario
    orden.motivo = motivo
    orden.save()


def _ligar_lo_pagado(factura: Factura) -> None:
    """Con lo que se pagó antes de que llegara; primero, lo del mismo monto."""
    falta = factura.total
    solos = Egreso.objects.select_for_update().filter(
        orden=factura.orden, factura=None, anulado=None
    )
    for pago in sorted(solos, key=lambda p: (p.monto != falta, p.pk)):
        if not falta:
            return
        sobra = pago.monto - falta
        if sobra > HOLGURA:
            # Lo demás espera otra factura. En el banco siguen siendo un solo pago.
            Egreso.objects.create(
                orden=pago.orden,
                monto=sobra,
                archivo=pago.archivo,
                **{campo: getattr(pago, campo) for campo in DEL_MISMO_PAGO},
            )
            pago.monto = falta
        pago.factura = factura
        pago.save(update_fields=["monto", "factura"])
        falta = max(falta - pago.monto, Decimal(0))


@transaction.atomic
def facturar(orden: Orden, usuario, *, xml: cfdi.Cfdi, archivo: bytes) -> None:
    """Guarda la factura del proveedor. Lo que pase de lo autorizado, lo autoriza."""
    orden = _apartar(orden, *YA_AUTORIZADA)
    # Apartado: la misma factura no se paga dos veces, ni con otra orden.
    proveedor = Tercero.objects.select_for_update().get(pk=orden.proveedor_id)
    repetida = (
        Factura.objects.filter(folio_fiscal=xml.folio_fiscal, anulado=None)
        .select_related("orden")
        .first()
    )
    if repetida:
        msg = f"Esa factura ya está en {repetida.orden.folio}."
        raise ValidationError({"xml": msg})
    if not proveedor.rfc:
        proveedor.rfc = xml.rfc
        proveedor.save(update_fields=["rfc"])
    if proveedor.rfc.upper() != xml.rfc:
        msg = (
            f"Esa factura la hizo {xml.emisor} ({xml.rfc}), y el RFC de "
            f"{proveedor.nombre} es {proveedor.rfc}."
        )
        raise ValidationError({"xml": msg})
    if orden.facturado + xml.total > orden.total + HOLGURA:
        if not permisos_de(usuario).autoriza_compras:
            msg = (
                f"Pasa de los ${orden.total:,.2f} que se autorizaron. Si está bien, la "
                "guarda quien autoriza las compras."
            )
            raise PermissionDenied(msg)
        _comprobar_que_no_es_suya(orden, usuario)
    factura = Factura.objects.create(
        orden=orden,
        folio=xml.folio,
        folio_fiscal=xml.folio_fiscal,
        metodo=xml.metodo,
        fecha=xml.fecha,
        total=xml.total,
        archivo=archivo,
        xml=xml.contenido,
        enlace_sat=xml.enlace_sat,
        guardada_por=usuario,
    )
    _ligar_lo_pagado(factura)


def _la_factura(orden: Orden, factura: int) -> Factura:
    """La que se vio en pantalla, si no la anularon mientras."""
    for f in orden.vigentes:
        if f.pk == factura:
            return f
    msg = "Esa factura ya no está. Cierra la orden y vuelve a abrirla."
    raise ValidationError({"detail": msg})


@transaction.atomic
def verificar(orden: Orden, usuario, *, factura: int, archivo: bytes) -> None:
    """Guarda el comprobante de vigencia; cuenta el último, que es el que vale."""
    verificada = _la_factura(_apartar(orden, *YA_AUTORIZADA), factura)
    verificada.vigencia = archivo
    verificada.verificada_por = usuario
    verificada.verificada = timezone.now()
    verificada.save(update_fields=["vigencia", "verificada_por", "verificada"])


@transaction.atomic
def pagar(orden: Orden, usuario, *, factura: int | None, **datos) -> None:
    """Anota lo que se le pagó al proveedor; no necesita otra autorización.

    Sin factura, es que se pagó antes de que la mandara: se liga al guardarla.
    """
    orden = _apartar(orden, *YA_AUTORIZADA)
    _comprobar_dia(datos["fecha"], timezone.localdate(orden.autorizada), "autorizó")
    pagada = _la_factura(orden, factura) if factura else None
    if pagada and datos["monto"] > pagada.saldo:
        msg = f"De esa factura faltan por pagar ${pagada.saldo:,.2f}."
        raise ValidationError({"monto": msg})
    if not pagada and datos["monto"] > orden.por_facturar + HOLGURA:
        falta = max(orden.por_facturar, Decimal(0))
        msg = f"De lo autorizado, ${falta:,.2f} no tienen factura ni pago."
        raise ValidationError({"monto": msg})
    iguales = orden.pagos.filter(clave__iexact=datos["clave"], anulado=None)
    if iguales.filter(factura=pagada).exists():
        msg = "Ese pago ya está registrado."
        raise ValidationError({"clave": msg})
    llego = orden.valor_recibido
    van = orden.pagado + datos["monto"]
    if llego < orden.total and van > llego + HOLGURA and not datos["motivo"]:
        msg = f"Lo que ha llegado vale ${llego:,.2f}. Escribe por qué se paga antes."
        raise ValidationError({"motivo": msg})
    Egreso.objects.create(orden=orden, factura=pagada, pagado_por=usuario, **datos)
    conciliacion.ligar({datos["fecha"]})


@transaction.atomic
def complementar(
    orden: Orden, usuario, *, xml: cfdi.Complemento, archivo: bytes
) -> None:
    """Liga el complemento con sus pagos: la misma factura y el mismo monto.

    Si también es de pagos de otras órdenes, de una vez quedan ligados.
    """
    orden = _apartar(orden, *YA_AUTORIZADA)
    ese = Complemento.objects.filter(folio_fiscal=xml.folio_fiscal).first()
    suyos: list[Egreso] = []
    for pagado in xml.pagados:
        pagos = Egreso.objects.select_for_update(of=("self",)).filter(
            factura__folio_fiscal=pagado.factura, monto=pagado.monto, anulado=None
        )
        ya = [p for p in pagos if ese and p.complemento_id == ese.pk]
        libres = [p for p in pagos if not p.complemento_id and p not in suyos]
        # De dos pagos iguales, el de ese día.
        libres.sort(key=lambda p: (p.fecha != pagado.fecha, p.pk))
        suyos += ya[:1] or libres[:1]
    if not any(p.orden_id == orden.pk for p in suyos):
        msg = (
            "Ese complemento no es de un pago de esta orden: no coinciden la factura "
            "y el monto, o ese pago ya tiene el suyo."
        )
        raise ValidationError({"xml": msg})
    ese = ese or Complemento.objects.create(
        folio_fiscal=xml.folio_fiscal,
        xml=xml.contenido,
        archivo=archivo,
        guardado_por=usuario,
    )
    Egreso.objects.filter(pk__in=[p.pk for p in suyos]).update(complemento=ese)


def _anular(vigentes, usuario, motivo: str) -> None:
    """Se anula lo que se vio en pantalla; si ya no está, se avisa."""
    if not vigentes.filter(anulado=None).update(
        motivo_anulacion=motivo, anulado_por=usuario, anulado=timezone.now()
    ):
        msg = "Ya estaba anulado. Cierra la orden y vuelve a abrirla."
        raise ValidationError({"detail": msg})


@transaction.atomic
def anular_factura(orden: Orden, usuario, *, id: int, motivo: str) -> None:  # noqa: A002
    """Se guardó mal, o el proveedor la cambió: lo ya pagado espera la otra."""
    orden = _apartar(orden, *YA_AUTORIZADA)
    pagos = orden.pagos.filter(factura=id, anulado=None)
    if pagos.exclude(complemento=None).exists():
        msg = "Un pago ya tiene su complemento de esa factura. Primero anula el pago."
        raise ValidationError({"detail": msg})
    _anular(orden.facturas.filter(pk=id), usuario, motivo)
    pagos.update(factura=None)


@transaction.atomic
def anular_pago(orden: Orden, usuario, *, id: int, motivo: str) -> None:  # noqa: A002
    """Se anotó mal o el banco lo regresó; la factura vuelve a deberse."""
    orden = _apartar(orden, *YA_AUTORIZADA)
    pago = orden.pagos.select_for_update().filter(pk=id)
    if any(p.salida_id for p in pago):
        msg = "Ese pago ya se vio en el banco. Primero deshaz su conciliación."
        raise ValidationError({"detail": msg})
    _anular(pago, usuario, motivo)
