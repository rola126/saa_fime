"""Pedir una compra, hacer su orden y moverla hasta que llega.

Lo que no se puede hacer sale como ``ValidationError``, junto a su campo.
"""

from datetime import date, datetime

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.serializers import ValidationError

from constancias.models import permisos_de
from pagos.models import Concepto, Tercero

from .models import Orden, Recepcion, Recibido, Renglon, Requerido, Requisicion


def _proveedor(nombre: str) -> Tercero:
    """El de ese nombre; se registra la primera vez."""
    proveedor, _ = Tercero.objects.get_or_create(
        nombre__iexact=nombre, defaults={"nombre": nombre}
    )
    if not proveedor.es_proveedor:  # nuevo, o hasta hoy solo era cliente
        proveedor.es_proveedor = True
        proveedor.save(update_fields=["es_proveedor"])
    return proveedor


def _producto(nombre: str, unidad: str, numero: str) -> Concepto:
    """El de ese nombre; se agrega al catálogo la primera vez, solo para comprar.

    ``numero`` es el nuestro: si ya tenía, se queda el del catálogo.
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
        raise ValidationError({"renglones": msg})
    if numero and not producto.numero:
        if otro := Concepto.objects.filter(numero__iexact=numero).first():
            msg = f"El número de parte {numero} ya es de «{otro}»."
            raise ValidationError({"renglones": msg})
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
        producto = _producto(r["nombre"], r["unidad"], r["numero"])
        datos = {**r, "numero": producto.numero}
        Renglon.objects.create(orden=orden, producto=producto, **datos)
    return orden


@transaction.atomic
def autorizar(orden: Orden, usuario, vista: datetime) -> None:
    """Se autoriza la que se vio: si alguien la cambió después, se avisa."""
    orden = _apartar(orden, "por_autorizar")
    if orden.cambiada != vista:
        msg = "Alguien la cambió mientras la veías. Ábrela otra vez y revísala."
        raise ValidationError({"detail": msg})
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
    Recibido.objects.bulk_create(
        Recibido(recepcion=recepcion, renglon=r, cantidad=llego[r.pk])
        for r in falta
        if r.pk in llego
    )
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
    orden.cancelada, orden.cancelada_por = timezone.now(), usuario
    orden.motivo = motivo
    orden.save()
