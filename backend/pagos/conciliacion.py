"""Conciliar: qué depósito del banco comprueba cada pago.

El sistema propone y una persona confirma: nada se acredita solo. Lo único que se liga
sin preguntar es un pago que alguien ya confirmó con el folio que trae el depósito.
"""

import re
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache

from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.utils import timezone
from rest_framework.serializers import ValidationError

from constancias.padron import _sin_acentos

from . import services
from .banco import Abono
from .models import Deposito, Ficha, Pago

TARDANZA = timedelta(days=30)
FOLIO_MINIMO = 5  # uno más corto sale por casualidad en cualquier renglón


@transaction.atomic
def cargar(abonos: list[Abono], archivo: str, usuario) -> dict:
    """Guarda los depósitos que faltan y liga los pagos que ya estaban confirmados.

    El mismo periodo se puede subir muchas veces. De un día y un monto se guardan
    tantos depósitos como traiga el archivo que más trajo; así, aunque el banco escriba
    distinto la descripción en otro formato, un depósito no entra dos veces.
    """
    grupos: dict[tuple, list[str]] = {}
    for a in abonos:
        grupos.setdefault((a.fecha, a.monto), []).append(a.descripcion)
    dias = [a.fecha for a in abonos]
    guardados: dict[tuple, list[str]] = {}
    for d in Deposito.objects.filter(fecha__range=(min(dias), max(dias))):
        guardados.setdefault((d.fecha, d.monto), []).append(d.descripcion)

    nuevos = []
    for (fecha, monto), textos in grupos.items():
        ya = guardados.get((fecha, monto), [])
        distintos = list((Counter(textos) - Counter(ya)).elements())
        nuevos += [
            Deposito(
                fecha=fecha,
                monto=monto,
                descripcion=texto,
                orden=orden,
                archivo=archivo[:120],
                subido_por=usuario,
            )
            for orden, texto in enumerate(
                distintos[: max(0, len(textos) - len(ya))], start=len(ya)
            )
        ]
    # Si dos personas suben el mismo archivo a la vez, el orden repetido no entra.
    Deposito.objects.bulk_create(nuevos, ignore_conflicts=True)
    for pago in Pago.objects.filter(anulado=None, deposito=None, fecha__in=set(dias)):
        ligar(pago)
    return {
        "nuevos": len(nuevos),
        "repetidos": len(abonos) - len(nuevos),
        "desde": min(dias),
        "hasta": max(dias),
    }


@lru_cache(maxsize=4096)  # cada folio se busca en todos los depósitos del periodo
def _junto(texto: str) -> str:
    """Solo letras y números, para comparar sin importar espacios ni guiones."""
    return re.sub(r"[^A-Z0-9]", "", _sin_acentos(texto))


def _trae(deposito: Deposito, folio: str) -> bool:
    """Si el depósito trae ese folio entero, aunque lleve espacios, guiones o ceros.

    Uno que solo sea parte de otro más largo no cuenta: sería el pago de alguien más.
    """
    letras = _junto(folio)
    if len(letras) < FOLIO_MINIMO or letras not in _junto(deposito.descripcion):
        return False
    entero = rf"(?<![A-Z0-9])0*{'[^A-Z0-9]*'.join(letras)}(?![A-Z0-9])"
    return re.search(entero, _sin_acentos(deposito.descripcion)) is not None


def ligar(pago: Pago) -> None:
    """Si el banco ya trae el depósito de ese pago, con su folio, lo deja ligado."""
    libres = Deposito.objects.filter(pago=None, fecha=pago.fecha, monto=pago.monto)
    suyo = next((d for d in libres if _trae(d, pago.clave)), None)
    if suyo:
        Deposito.objects.filter(pk=suyo.pk, pago=None).update(pago=pago)


@transaction.atomic
def conciliar(deposito: Deposito, ficha: Ficha, usuario, motivo: str = "") -> None:
    """La persona dice de quién es: confirma el pago, o liga el que ya se confirmó."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    deposito = Deposito.objects.select_for_update().get(pk=deposito.pk)
    pago = ficha.pago
    if deposito.pago_id or Deposito.objects.filter(pago=pago, pago__isnull=False):
        msg = "Ese depósito o esa ficha ya se conciliaron. Vuelve a cargar la página."
        raise ValidationError({"detail": msg})
    if pago is None:
        suyo = _trae(deposito, ficha.folio_ticket)
        pago = services.confirmar_pago(
            ficha,
            usuario,
            fecha=deposito.fecha,
            monto=deposito.monto,
            clave=ficha.folio_ticket if suyo else f"DEP-{deposito.pk}",
            motivo=motivo,
        )
    elif (pago.fecha, pago.monto) != (deposito.fecha, deposito.monto):
        msg = "Esa ficha ya se pagó con otro depósito: no es del mismo día y monto."
        raise ValidationError({"detail": msg})
    deposito.pago = pago
    deposito.save(update_fields=["pago"])


def _de_quien(deposito, fichas: list[dict], a_mano: list[int]) -> tuple:
    """La ficha que se propone y por qué; ninguna si hay más de una igual de buena."""
    palabras = set(re.split(r"[^A-Z0-9Ñ]+", _sin_acentos(deposito.descripcion)))
    dia = deposito.fecha
    iguales = [f for f in fichas if f["monto"] == deposito.monto and f["dia"] <= dia]
    for porque, candidatas in (
        ("folio", [f for f in fichas if _trae(deposito, f["folio"])]),
        ("referencia", [f for f in fichas if _trae(deposito, f["referencia"])]),
        ("matricula", [f for f in iguales if f["matricula"] in palabras]),
        ("nombre", [f for f in iguales if f["nombre"] and f["nombre"] <= palabras]),
        ("a_mano", [{"id": ficha} for ficha in a_mano]),
        # Lo único que queda de un depósito en ventanilla: el monto y los días.
        ("monto", [f for f in iguales if f["avisada"] and dia <= f["avisada"]]),
    ):
        if len(candidatas) == 1:
            return candidatas[0]["id"], porque
        if candidatas:
            return None, "varias"
    return None, ""


def _suma(consulta) -> dict:
    datos = consulta.aggregate(n=Count("pk"), total=Sum("monto", default=0))
    return {"pagos": datos["n"], "total": f"{datos['total']:.2f}"}


def _de_ficha(ficha: Ficha) -> dict:
    return {
        "id": ficha.pk,
        "alumno": ficha.alumno.nombre,
        "matricula": ficha.alumno.matricula,
        "concepto": ficha.concepto.nombre,
        "monto": str(ficha.monto),
    }


def estado(desde: date | None = None, hasta: date | None = None) -> dict:
    """Cómo va la conciliación de un periodo, por el día del depósito."""
    periodo = Q(fecha__gte=desde or date.min, fecha__lte=hasta or date.max)
    depositos = Deposito.objects.filter(periodo)
    libres = list(depositos.filter(pago=None).order_by("-fecha", "-monto", "pk"))
    ultimo = Deposito.objects.aggregate(ultimo=Max("fecha"))["ultimo"]
    # De los días que todavía no se suben no se puede decir que falte el depósito.
    sin_deposito = list(
        Pago.objects.filter(
            periodo, anulado=None, deposito=None, fecha__lte=ultimo or date.min
        )
        .select_related("ficha__alumno", "ficha__concepto")
        .order_by("-fecha", "pk")
    )
    por_pagar = []
    if libres:
        # Quien paga tarde y no avisa se encuentra; las más viejas, en su ficha.
        vencidas = libres[-1].fecha - TARDANZA
        por_pagar = list(
            Ficha.objects.exclude(pagos__in=Pago.objects.filter(anulado=None))
            .filter(Q(avisada__isnull=False) | Q(vence__date__gte=vencidas))
            .select_related("alumno", "concepto")
            .order_by("alumno__nombre", "pk")
        )

    fichas = [
        {
            "id": f.pk,
            "monto": f.monto,
            "dia": timezone.localdate(f.creada),
            "avisada": f.avisada and timezone.localdate(f.avisada),
            "folio": f.folio_ticket,
            "referencia": f.referencia,
            "matricula": f.alumno.matricula,
            "nombre": {p for p in _sin_acentos(f.alumno.nombre).split() if len(p) > 2},
        }
        for f in por_pagar
    ]
    a_mano: dict[tuple, list[int]] = {}
    for p in sin_deposito:
        a_mano.setdefault((p.fecha, p.monto), []).append(p.ficha_id)
    propuestas = {
        d.pk: _de_quien(d, fichas, a_mano.get((d.fecha, d.monto), [])) for d in libres
    }
    # Por el puro monto no se sabe cuál es si le queda a más de un depósito.
    veces = Counter(ficha for ficha, _ in propuestas.values())
    for d, (ficha, porque) in propuestas.items():
        if veces[ficha] > 1 and porque in ("a_mano", "monto"):
            propuestas[d] = (None, "varias")
    return {
        "ultimo": ultimo,
        "banco": _suma(depositos),
        "conciliado": _suma(depositos.exclude(pago=None)),
        "sin_dueno": _suma(depositos.filter(pago=None)),
        "libres": [
            {
                "id": d.pk,
                "fecha": d.fecha,
                "monto": str(d.monto),
                "descripcion": d.descripcion,
                "propuesta": propuestas[d.pk][0],
                "porque": propuestas[d.pk][1],
            }
            for d in libres
        ],
        "por_pagar": [_de_ficha(f) for f in por_pagar],
        "sin_deposito": [
            {
                **_de_ficha(p.ficha),
                "fecha": p.fecha,
                "monto": str(p.monto),
                "clave": p.clave,
            }
            for p in sin_deposito
        ],
    }
