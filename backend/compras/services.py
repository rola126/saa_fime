"""Hacer órdenes de compra y moverlas: por autorizar, autorizada y recibida.

Lo que no se puede hacer sale como ``ValidationError``, junto a su campo.
"""

from datetime import date, datetime

from django.db import transaction
from django.utils import timezone
from rest_framework.serializers import ValidationError

from pagos.models import Concepto, Tercero

from .models import Orden, Renglon


def _proveedor(nombre: str) -> Tercero:
    """El de ese nombre; se registra la primera vez."""
    proveedor, _ = Tercero.objects.get_or_create(
        nombre__iexact=nombre, defaults={"nombre": nombre}
    )
    if not proveedor.es_proveedor:  # nuevo, o hasta hoy solo era cliente
        proveedor.es_proveedor = True
        proveedor.save(update_fields=["es_proveedor"])
    return proveedor


def _producto(nombre: str, unidad: str) -> Concepto:
    """El de ese nombre; se agrega al catálogo la primera vez, solo para comprar."""
    iguales = Concepto.objects.filter(nombre__iexact=nombre)
    producto = iguales.order_by("-se_compra", "id").first()
    if producto is None:
        return Concepto.objects.create(
            nombre=nombre, unidad=unidad, se_compra=True, activo=False
        )
    if not producto.se_compra:
        msg = (
            f"«{producto}» no está marcado para comprar. El administrador lo cambia en "
            "Productos y servicios."
        )
        raise ValidationError({"renglones": msg})
    return producto


def _apartar(orden: Orden, *situaciones: str) -> Orden:
    """La misma, apartada para que no la muevan dos personas a la vez."""
    orden = Orden.objects.select_for_update().get(pk=orden.pk)
    if orden.situacion not in situaciones:
        msg = "Ya cambió de situación. Ciérrala y vuelve a abrirla."
        raise ValidationError({"detail": msg})
    return orden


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
    else:
        orden = Orden(creada_por=usuario)
    orden.proveedor = _proveedor(proveedor)
    orden.iva, orden.notas = iva, notas
    orden.save()
    Renglon.objects.bulk_create(
        Renglon(orden=orden, producto=_producto(r["nombre"], r["unidad"]), **r)
        for r in renglones
    )
    return orden


@transaction.atomic
def autorizar(orden: Orden, usuario, vista: datetime) -> None:
    """Se autoriza la que se vio: si alguien la cambió después, se avisa."""
    orden = _apartar(orden, "por_autorizar")
    if orden.cambiada != vista:
        msg = "Alguien la cambió mientras la veías. Ábrela otra vez y revísala."
        raise ValidationError({"detail": msg})
    orden.autorizada, orden.autorizada_por = timezone.now(), usuario
    orden.save()


@transaction.atomic
def recibir(orden: Orden, usuario, fecha: date) -> None:
    """Ya llegó todo."""
    orden = _apartar(orden, "autorizada")
    if not timezone.localdate(orden.autorizada) <= fecha <= timezone.localdate():
        msg = "Tiene que ser entre el día en que se autorizó y hoy."
        raise ValidationError({"fecha": msg})
    orden.recibida, orden.recibida_por = fecha, usuario
    orden.save()


@transaction.atomic
def cancelar(orden: Orden, usuario, motivo: str) -> None:
    """Ya no se compra, y por qué. Lo recibido no se cancela."""
    orden = _apartar(orden, "por_autorizar", "autorizada")
    orden.cancelada, orden.cancelada_por = timezone.now(), usuario
    orden.motivo = motivo
    orden.save()
