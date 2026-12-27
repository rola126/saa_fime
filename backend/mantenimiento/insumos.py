"""Las existencias, como en Dolibarr: lo que hay es la suma de sus movimientos."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.serializers import ValidationError

from .models import Insumo, Movimiento

Tipo = Movimiento.Tipo


def por_almacen(insumo: Insumo) -> dict[str, Decimal]:
    """Cuánto hay en cada uno."""
    sumas = insumo.movimientos.order_by("almacen").values_list("almacen")
    return {a: n for a, n in sumas.annotate(Sum("cantidad")) if n}


def usado(insumo: Insumo) -> Decimal:
    """Lo que salió en los últimos 30 días."""
    desde = timezone.now() - timedelta(days=30)
    salidas = insumo.movimientos.filter(tipo=Tipo.SALIDA, fecha__gte=desde)
    return -(salidas.aggregate(n=Sum("cantidad"))["n"] or Decimal(0))


def _hay(insumo: Insumo, almacen: str) -> Decimal:
    return por_almacen(insumo).get(almacen, Decimal(0))


@transaction.atomic
def mover(  # noqa: PLR0913
    insumo: Insumo, usuario, *, tipo, cantidad, almacen, destino="", nota=""
) -> None:
    """Entró, salió, se cambió de almacén o se contó y se corrige."""
    # Dos personas no sacan a la vez lo último que queda.
    insumo = Insumo.objects.select_for_update().get(pk=insumo.pk)
    hay = _hay(insumo, almacen)
    if tipo in (Tipo.SALIDA, Tipo.TRASLADO) and cantidad > hay:
        msg = (
            f"En {almacen} solo hay {hay.normalize():f}. Si de verdad hay más, primero "
            "cuéntalo."
        )
        raise ValidationError({"cantidad": msg})
    signo = {Tipo.ENTRADA: cantidad, Tipo.CONTEO: cantidad - hay}.get(tipo, -cantidad)
    datos = {"insumo": insumo, "tipo": tipo, "usuario": usuario, "nota": nota}
    Movimiento.objects.create(cantidad=signo, almacen=almacen, **datos)
    if tipo == Tipo.TRASLADO:
        Movimiento.objects.create(cantidad=cantidad, almacen=destino, **datos)


@transaction.atomic
def contar(usuario, *, almacen, contados) -> int:
    """El inventario físico: vale lo que se contó, y queda cuánto faltaba o sobraba."""
    for c in sorted(contados, key=lambda c: c["insumo"].pk):
        mover(
            c["insumo"],
            usuario,
            tipo=Tipo.CONTEO,
            cantidad=c["cantidad"],
            almacen=almacen,
            nota="Inventario",
        )
    return len(contados)


def de_una_compra(recibidos, usuario) -> None:
    """Lo que se confirma que llegó entra solo al almacén de cada insumo.

    Si esa entrega se deshace en Compras, su movimiento se borra con ella.
    """
    productos = [r.renglon.producto_id for r in recibidos]
    suyos = {i.producto_id: i for i in Insumo.objects.filter(producto__in=productos)}
    for r in recibidos:
        if not (insumo := suyos.get(r.renglon.producto_id)):
            continue
        unidad = r.renglon.unidad
        misma = not unidad or unidad.lower() == insumo.unidad.lower()
        nota = f"Compra {r.renglon.orden.folio}"
        if not misma:  # se compra por caja y se gasta por pieza
            nota += (
                f": llegó por {unidad} ({r.cantidad.normalize():f}). Anota cuánto es."
            )
        Movimiento.objects.create(
            insumo=insumo,
            tipo=Tipo.ENTRADA,
            cantidad=r.cantidad if misma else 0,
            almacen=insumo.almacen,
            nota=nota,
            recibido=r,
            usuario=usuario,
        )
