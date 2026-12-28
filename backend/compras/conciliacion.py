"""Conciliar lo que sale de la cuenta.

De la cuenta solo salen pagos, y todo pago lleva su factura, aunque a veces llegue
después. Por eso una salida solo se concilia con un pago registrado en una orden; si no
lo hay, eso es lo que falta. Como con los ingresos, el sistema propone y una persona
confirma. La devolución de un depósito es lo único que no lleva factura, y se liga desde
el depósito (``pagos.conciliacion.devolver``).
"""

from collections import Counter
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.serializers import ValidationError

from pagos import conciliacion as lo_que_entra
from pagos.banco import Movimiento
from pagos.conciliacion import (
    ARCHIVOS_MANUALES,
    MANUAL,
    MANUAL_DIRECTO,
    del_nombre,
    en,
    guardar,
    palabras_de,
    siguiente_orden,
    suma,
    trae,
)
from pagos.models import Deposito

from .models import Egreso, Salida


def _libres():
    """Los pagos registrados que no se han visto en el banco."""
    return (
        Egreso.objects.filter(anulado=None, salida=None)
        .select_related("orden__proveedor", "factura")
        .order_by("-fecha", "pk")
    )


def juntar(egresos) -> list[dict]:
    """Los pagos como los ve el banco: una transferencia puede pagar varias facturas."""
    grupos: dict[tuple, list[Egreso]] = {}
    for e in egresos:
        de = (e.orden.proveedor_id, e.fecha, e.clave.upper())
        grupos.setdefault(de, []).append(e)
    return [
        {
            "id": suyos[0].pk,
            "orden": suyos[0].orden_id,
            "proveedor": suyos[0].orden.proveedor.nombre,
            "facturas": ", ".join(
                e.factura.folio if e.factura else "por llegar" for e in suyos
            ),
            "fecha": suyos[0].fecha,
            "monto": str(sum(e.monto for e in suyos)),
            "clave": suyos[0].clave,
            "egresos": [e.pk for e in suyos],
        }
        for suyos in grupos.values()
    ]


def _ligar(salida: Salida, pago: dict, usuario=None) -> None:
    Egreso.objects.filter(pk__in=pago["egresos"]).update(salida=salida)
    Salida.objects.filter(pk=salida.pk).update(
        conciliado=timezone.now(), conciliado_por=usuario
    )


@transaction.atomic
def ligar(dias: set[date]) -> None:
    """Concilia solo lo que no deja duda: el mismo día, el mismo monto y su clave."""
    salidas = list(
        Salida.objects.select_for_update().filter(conciliado=None, fecha__in=dias)
    )
    for pago in juntar(_libres().filter(fecha__in=dias)):
        for salida in salidas:
            suyo = (salida.fecha, str(salida.monto)) == (pago["fecha"], pago["monto"])
            if suyo and trae(salida, pago["clave"]):
                _ligar(salida, pago)
                salidas.remove(salida)
                break


@transaction.atomic
def cargar(cargos: list[Movimiento], archivo: str, usuario) -> int:
    """Guarda lo que salió y falta, y liga los pagos que ya estaban registrados."""
    nuevas = guardar(Salida, cargos, archivo, usuario)
    ligar({c.fecha for c in cargos})
    return nuevas


@transaction.atomic
def conciliar(salida: Salida, usuario, *, pago: Egreso) -> None:
    """La persona dice qué pago es; tiene que ser del mismo monto."""
    salida = Salida.objects.select_for_update().get(pk=salida.pk)
    del_dia = _libres().filter(fecha=pago.fecha).select_for_update(of=("self",))
    suyo = next((p for p in juntar(del_dia) if pago.pk in p["egresos"]), None)
    if salida.conciliado or suyo is None:
        msg = "Eso ya se concilió o se anuló. Vuelve a cargar la página."
        raise ValidationError({"detail": msg})
    if suyo["monto"] != str(salida.monto):
        msg = f"Ese pago se registró por ${suyo['monto']}: no es el mismo monto."
        raise ValidationError({"detail": msg})
    _ligar(salida, suyo, usuario)


@transaction.atomic
def registrar_manual(
    usuario, *, fecha: date, monto: Decimal, descripcion: str
) -> Salida:
    """Registra una salida del banco capturada a mano para conciliarla después."""
    return Salida.objects.create(
        fecha=fecha,
        monto=monto,
        descripcion=descripcion.strip()[:500],
        orden=siguiente_orden(Salida, fecha, monto),
        archivo=MANUAL,
        subido_por=usuario,
        conciliado=None,
    )


@transaction.atomic
def conciliar_manual(
    pago: Egreso, usuario, *, fecha: date | None = None, descripcion: str = ""
) -> Salida:
    """Concilia directamente un pago registrado en Compras sin subir archivo."""
    del_dia = _libres().filter(fecha=pago.fecha).select_for_update(of=("self",))
    suyo = next((p for p in juntar(del_dia) if pago.pk in p["egresos"]), None)
    if suyo is None:
        msg = "Eso ya se concilió o se anuló. Vuelve a cargar la página."
        raise ValidationError({"detail": msg})
    dia = fecha or suyo["fecha"]
    if dia < suyo["fecha"]:
        msg = "La fecha del banco no puede ser anterior al pago."
        raise ValidationError({"fecha": msg})
    monto = Decimal(suyo["monto"])
    texto = (descripcion or "").strip() or (
        f"Conciliación manual · {suyo['proveedor']} ({suyo['clave']})"
    )
    salida = Salida.objects.create(
        fecha=dia,
        monto=monto,
        descripcion=texto[:500],
        orden=siguiente_orden(Salida, dia, monto),
        archivo=MANUAL_DIRECTO,
        subido_por=usuario,
    )
    _ligar(salida, suyo, usuario)
    return salida


@transaction.atomic
def eliminar_manual(salida: Salida) -> None:
    """Borra una salida capturada a mano mientras no esté conciliada."""
    salida = Salida.objects.select_for_update().get(pk=salida.pk)
    if salida.archivo not in ARCHIVOS_MANUALES:
        msg = "Los movimientos que vinieron del banco no se eliminan."
        raise ValidationError({"detail": msg})
    from contabilidad.models import GastoDirecto

    ligada = (
        salida.conciliado is not None
        or salida.devuelve_id is not None
        or salida.pagos.exists()
        or GastoDirecto.objects.filter(salida=salida).exists()
    )
    if ligada:
        raise ValidationError({"detail": "Primero deshaz su conciliación."})
    salida.delete()


@transaction.atomic
def deshacer(salida: Salida) -> bool:
    """Vuelve a quedar por conciliar; si era manual directa, se elimina."""
    if salida.devuelve:
        lo_que_entra.deshacer(salida.devuelve)
        return False
    from contabilidad.models import GastoDirecto

    GastoDirecto.objects.filter(salida=salida).update(salida=None)
    Egreso.objects.filter(salida=salida).update(salida=None)
    if salida.archivo == MANUAL_DIRECTO:
        Salida.objects.filter(pk=salida.pk).delete()
        return True
    Salida.objects.filter(pk=salida.pk).update(conciliado=None, conciliado_por=None)
    return False


def _cual(salida: Salida, pagos: list[dict]) -> tuple:
    """El pago que se propone y por qué; ninguno si hay más de uno igual de bueno."""
    iguales = [p for p in pagos if p["monto"] == str(salida.monto)]
    # Un cheque se cobra días después; antes de registrarse no pudo salir.
    antes = [p for p in iguales if p["fecha"] <= salida.fecha]
    ese_dia = [p for p in antes if p["fecha"] == salida.fecha]
    palabras = palabras_de(salida)

    def suyos(de: list[dict]) -> list[dict]:
        nombres = ((p, del_nombre(p["proveedor"])) for p in de)
        return [p for p, nombre in nombres if nombre and nombre <= palabras]

    for porque, posibles in (
        ("clave", [p for p in iguales if trae(salida, p["clave"])]),
        ("proveedor", suyos(ese_dia)),
        ("proveedor", suyos(antes)),
        ("monto", ese_dia),
        ("monto", antes),
    ):
        if len(posibles) == 1:
            return posibles[0]["id"], porque
        if posibles:
            return None, "varias"
    return None, ""


def estado(desde: date | None = None, hasta: date | None = None) -> dict:
    """Cómo va un periodo, por el día del banco."""
    periodo = en(desde, hasta)
    salidas = Salida.objects.filter(periodo)
    por_conciliar = salidas.filter(conciliado=None)
    pagos = juntar(_libres())
    propuestas = {s: _cual(s, pagos) for s in por_conciliar}
    # Sin su clave no se sabe cuál es si le queda a más de una salida.
    veces = Counter(pago for pago, _ in propuestas.values())
    for s, (pago, porque) in propuestas.items():
        if pago and veces[pago] > 1 and porque != "clave":
            propuestas[s] = (None, "varias")
    devolver = Deposito.objects.filter(
        conciliado=None, apartado=Deposito.Apartado.POR_DEVOLVER
    ).values_list("monto", "fecha")
    return {
        "ultimo": Salida.objects.aggregate(ultimo=Max("fecha"))["ultimo"],
        "banco": suma(salidas),
        "conciliado": suma(salidas.exclude(conciliado=None)),
        "falta": suma(por_conciliar),
        "por_conciliar": [
            {
                "id": s.pk,
                "fecha": s.fecha,
                "monto": str(s.monto),
                "descripcion": s.descripcion,
                "propuesta": pago,
                "porque": porque,
                "es_devolucion": any(
                    s.monto == monto and s.fecha >= dia for monto, dia in devolver
                ),
                "manual": s.archivo in ARCHIVOS_MANUALES,
            }
            for s, (pago, porque) in propuestas.items()
        ],
        "pagos": pagos,
        "sin_banco": juntar(_libres().filter(periodo)),
    }
