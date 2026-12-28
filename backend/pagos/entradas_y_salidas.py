"""Lo que entró y salió de la cuenta, y lo que no cuadra: se ve sin cambiar nada.

Entró y salió es lo que dice el banco. Cada lado se reparte en lo que ya se sabe qué fue
y lo que falta conciliar, y siempre suma lo mismo.
"""

from datetime import date

from django.db.models import Max, Min, Q, Sum, Value

from compras.models import Egreso, Orden, Salida

from .conciliacion import POR_DEVOLVER, en, suma
from .models import Deposito, Pago
from .services import _por_concepto

DE_ORDENES = ("sin_factura", "sin_vigencia", "sin_complemento")


def _pendiente(consulta) -> dict:
    """Cuántos son, cuánto suman y desde cuándo."""
    return {**suma(consulta), "desde": consulta.aggregate(d=Min("fecha"))["d"]}


def _lado(movimientos, sabidos: list[tuple]) -> dict:
    """Lo que dice el banco y en qué se reparte, de más a menos."""
    falta = suma(movimientos.filter(conciliado=None))
    filas = sorted(sabidos, key=lambda fila: -fila[1])
    return {
        **suma(movimientos),
        "por_conciliar": falta,
        "de_que": [{"nombre": n, "total": f"{total:.2f}"} for n, total in filas],
    }


def _entro(periodo: Q) -> dict:
    """Por concepto; lo que no tiene ficha va junto."""
    depositos = Deposito.objects.filter(periodo)
    pagos = Pago.objects.filter(deposito__in=depositos).annotate(en_banco=Value(True))
    sabidos = [(c.nombre, fila["conciliado"]) for c, fila in _por_concepto(pagos)]
    sin_ficha = depositos.filter(pago=None).exclude(conciliado=None)
    # Lo que se devolvió no fue un ingreso: se dice aparte.
    for nombre, cuales in (
        ("Otros ingresos, sin ficha", sin_ficha.exclude(apartado=POR_DEVOLVER)),
        ("Depósitos que se devolvieron", sin_ficha.filter(apartado=POR_DEVOLVER)),
    ):
        if total := cuales.aggregate(total=Sum("monto"))["total"]:
            sabidos.append((nombre, total))
    return _lado(depositos, sabidos)


def _salio(periodo: Q) -> dict:
    """A quién se le pagó (proveedores, devoluciones y gastos/comisiones directas)."""
    salidas = Salida.objects.filter(periodo)
    pagado = Egreso.objects.filter(salida__in=salidas).order_by()
    por_proveedor = pagado.values_list("orden__proveedor", "orden__proveedor__nombre")
    por_proveedor = por_proveedor.annotate(total=Sum("monto"))
    sabidos = [(nombre, total) for _, nombre, total in por_proveedor]
    from contabilidad.models import GastoDirecto

    directos = (
        GastoDirecto.objects.filter(
            estado=GastoDirecto.Estado.AUTORIZADO, salida__in=salidas
        )
        .order_by()
        .values_list("rubro", "rubro__nombre")
        .annotate(total=Sum("monto"))
    )
    sabidos.extend((nombre, total) for _, nombre, total in directos)
    devueltas = salidas.exclude(devuelve=None)
    if total := devueltas.aggregate(total=Sum("monto"))["total"]:
        sabidos.append(("Depósitos que se devolvieron", total))
    return _lado(salidas, sabidos)


def _no_cuadra(ultimo: date | None, *, compras: bool) -> dict:
    """De cualquier fecha: entre más viejo, más urge."""
    # El último día del banco puede venir a medias: lo de ese día todavía no se cuenta.
    ya_debia_salir = Q(fecha__lt=ultimo) if ultimo else Q(pk=None)
    validados = Pago.objects.filter(anulado=None)
    depositos = Deposito.objects.filter(conciliado=None)
    pendientes = {
        "depositos": _pendiente(depositos.exclude(apartado=POR_DEVOLVER)),
        "por_devolver": _pendiente(depositos.filter(apartado=POR_DEVOLVER)),
        "validados": _pendiente(validados.filter(ya_debia_salir, deposito=None)),
        "sin_recibo": _pendiente(validados.filter(recibo=None)),
    }
    if compras:
        pagados = Egreso.objects.filter(ya_debia_salir, anulado=None, salida=None)
        pendientes["salidas"] = _pendiente(Salida.objects.filter(conciliado=None))
        pendientes["pagados"] = _pendiente(pagados)
        for clave in DE_ORDENES:
            pendientes[clave] = {"pagos": Orden.objects.en(clave).count()}
    return pendientes


def estado(
    desde: date | None = None, hasta: date | None = None, *, compras: bool
) -> dict:
    """Lo del periodo, por el día del banco; sin ``compras``, solo lo que entró."""
    periodo = en(desde, hasta)
    dias = [m.objects.aggregate(d=Max("fecha"))["d"] for m in (Deposito, Salida)]
    ultimo = max(filter(None, dias), default=None)
    return {
        "ultimo": ultimo,
        "entro": _entro(periodo),
        "salio": _salio(periodo) if compras else None,
        "no_cuadra": _no_cuadra(ultimo, compras=compras),
    }
