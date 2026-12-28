"""Conciliar: decir de qué es cada ingreso de la cuenta del banco.

Validar y conciliar van separados: validar es que una persona revisó que se pagó, y
conciliar, que su depósito está en el banco. Lo que no está en el banco no se concilia.
El sistema propone y una persona confirma; lo único que se liga sin preguntar es un pago
ya validado cuyo día, monto y folio son los del depósito.
"""

import re
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache

from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.serializers import ValidationError

from compras.models import Salida
from constancias.models import Alumno
from constancias.padron import _sin_acentos

from . import services
from .banco import Movimiento
from .models import Deposito, Ficha, MovimientoDelBanco, Pago

TARDANZA = timedelta(days=30)
FOLIO_MINIMO = 5  # uno más corto sale por casualidad en cualquier renglón
YA_SE_CONCILIO = "Eso ya se concilió. Vuelve a cargar la página."
POR_DEVOLVER = Deposito.Apartado.POR_DEVOLVER
MANUAL = "manual"
MANUAL_DIRECTO = "manual-directo"
ARCHIVOS_MANUALES = (MANUAL, MANUAL_DIRECTO)


def siguiente_orden(modelo, fecha: date, monto: Decimal) -> int:
    """Siguiente ``orden`` disponible para un movimiento del mismo día y monto."""
    ultimo = (
        modelo.objects.select_for_update()
        .filter(fecha=fecha, monto=monto)
        .order_by("-orden")
        .values_list("orden", flat=True)
        .first()
    )
    return 0 if ultimo is None else ultimo + 1


def guardar(modelo, movimientos: list[Movimiento], archivo: str, usuario) -> int:
    """Guarda los que faltan y dice cuántos eran.

    El mismo periodo se puede subir muchas veces. De un día y un monto se guardan
    tantos renglones como traiga el archivo que más trajo; así, aunque el banco escriba
    distinto la descripción en otro formato, uno no entra dos veces.
    """
    if not movimientos:
        return 0
    grupos: dict[tuple, list[str]] = {}
    for m in movimientos:
        grupos.setdefault((m.fecha, m.monto), []).append(m.descripcion)
    dias = [m.fecha for m in movimientos]
    guardados: dict[tuple, list[str]] = {}
    max_orden: dict[tuple, int] = {}
    for d in modelo.objects.filter(fecha__range=(min(dias), max(dias))):
        llave = (d.fecha, d.monto)
        guardados.setdefault(llave, []).append(d.descripcion)
        if d.orden > max_orden.get(llave, -1):
            max_orden[llave] = d.orden

    nuevos = []
    for (fecha, monto), textos in grupos.items():
        ya = guardados.get((fecha, monto), [])
        distintos = list((Counter(textos) - Counter(ya)).elements())
        inicio = max_orden.get((fecha, monto), -1) + 1
        nuevos += [
            modelo(
                fecha=fecha,
                monto=monto,
                descripcion=texto,
                orden=orden,
                archivo=archivo[:120],
                subido_por=usuario,
            )
            for orden, texto in enumerate(
                distintos[: max(0, len(textos) - len(ya))], start=inicio
            )
        ]
    # Si dos personas suben el mismo archivo a la vez, el orden repetido no entra.
    modelo.objects.bulk_create(nuevos, ignore_conflicts=True)
    return len(nuevos)


@transaction.atomic
def cargar(abonos: list[Movimiento], archivo: str, usuario) -> int:
    """Guarda los depósitos que faltan y liga los pagos que ya estaban validados."""
    nuevos = guardar(Deposito, abonos, archivo, usuario)
    dias = {a.fecha for a in abonos}
    for pago in Pago.objects.filter(anulado=None, deposito=None, fecha__in=dias):
        ligar(pago)
    return nuevos


@lru_cache(maxsize=4096)  # cada folio se busca en todos los depósitos del periodo
def _junto(texto: str) -> str:
    """Solo letras y números, para comparar sin importar espacios ni guiones."""
    return re.sub(r"[^A-Z0-9]", "", _sin_acentos(texto))


def trae(renglon: MovimientoDelBanco, folio: str) -> bool:
    """Si el renglón trae ese folio entero, aunque lleve espacios, guiones o ceros.

    Uno que solo sea parte de otro más largo no cuenta: sería el pago de alguien más.
    """
    letras = _junto(folio)
    if len(letras) < FOLIO_MINIMO or letras not in _junto(renglon.descripcion):
        return False
    entero = rf"(?<![A-Z0-9])0*{'[^A-Z0-9]*'.join(letras)}(?![A-Z0-9])"
    return re.search(entero, _sin_acentos(renglon.descripcion)) is not None


def del_nombre(nombre: str) -> set[str]:
    """Las palabras con que se reconoce; sin «de», «la» ni «SA»."""
    return {p for p in _sin_acentos(nombre).split() if len(p) > 2}


def palabras_de(renglon: MovimientoDelBanco) -> set[str]:
    """Las de su descripción, para buscar ahí un nombre."""
    return set(re.split(r"[^A-Z0-9Ñ]+", _sin_acentos(renglon.descripcion)))


def ligar(pago: Pago) -> None:
    """Si el banco ya trae el depósito de ese pago, con su folio, lo deja conciliado."""
    libres = Deposito.objects.filter(
        conciliado=None, fecha=pago.fecha, monto=pago.monto
    ).exclude(apartado=POR_DEVOLVER)
    suyo = next((d for d in libres if trae(d, pago.clave)), None)
    if suyo:
        Deposito.objects.filter(pk=suyo.pk, conciliado=None).update(
            pago=pago, conciliado=timezone.now(), apartado="", nota=""
        )


@transaction.atomic
def conciliar(
    deposito: Deposito,
    usuario,
    *,
    ficha: Ficha | None = None,
    motivo: str = "",
    concepto: str = "",
) -> None:
    """La persona dice de qué ficha es o, si no tiene ficha, qué fue.

    Si la ficha no estaba validada, también la valida. El día puede ser otro: el del
    banco es el del depósito; el de la ficha lo escribió quien la validó.
    """
    if ficha:
        ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    deposito = Deposito.objects.select_for_update().get(pk=deposito.pk)
    pago = ficha and ficha.pago
    if deposito.conciliado or (pago and hasattr(pago, "deposito")):
        raise ValidationError({"detail": YA_SE_CONCILIO})
    if deposito.apartado == POR_DEVOLVER:
        msg = "Está por devolver: si ya no se devuelve, dilo primero."
        raise ValidationError({"detail": msg})
    if ficha:
        if pago is None:
            suyo = trae(deposito, ficha.folio_ticket)
            pago = services.confirmar_pago(
                ficha,
                usuario,
                fecha=deposito.fecha,
                monto=deposito.monto,
                clave=ficha.folio_ticket if suyo else f"DEP-{deposito.pk}",
                motivo=motivo,
            )
        elif pago.monto != deposito.monto:
            msg = f"Esa ficha se validó por ${pago.monto:,.2f}: no es el mismo monto."
            raise ValidationError({"detail": msg})
    deposito.pago = pago
    deposito.concepto = concepto
    deposito.conciliado = timezone.now()
    deposito.conciliado_por = usuario
    deposito.apartado = deposito.nota = ""
    deposito.save()


def apartar(deposito: Deposito, *, como: str, nota: str) -> None:
    """Ya se buscó y no se sabe de quién es, o hay que regresarlo."""
    libre = Deposito.objects.filter(pk=deposito.pk, conciliado=None)
    if not libre.update(apartado=como, nota=nota):
        raise ValidationError({"detail": YA_SE_CONCILIO})


@transaction.atomic
def devolver(deposito: Deposito, usuario, *, salida: Salida) -> None:
    """Ya se regresó: lo dice el renglón del banco con el que salió."""
    deposito = Deposito.objects.select_for_update().get(pk=deposito.pk)
    salida = Salida.objects.select_for_update().get(pk=salida.pk)
    if deposito.conciliado or salida.conciliado:
        raise ValidationError({"detail": YA_SE_CONCILIO})
    if deposito.apartado != POR_DEVOLVER:
        raise ValidationError({"detail": "Primero di que hay que devolverlo."})
    if salida.monto != deposito.monto or salida.fecha < deposito.fecha:
        msg = "Tiene que ser del mismo monto y haber salido después."
        raise ValidationError({"detail": msg})
    salida.devuelve = deposito
    for renglon in (deposito, salida):
        renglon.conciliado = timezone.now()
        renglon.conciliado_por = usuario
        renglon.save()


@transaction.atomic
def registrar_manual(
    usuario, *, fecha: date, monto: Decimal, descripcion: str
) -> Deposito:
    """Registra un depósito del banco capturado a mano para conciliarlo después."""
    return Deposito.objects.create(
        fecha=fecha,
        monto=monto,
        descripcion=descripcion.strip()[:500],
        orden=siguiente_orden(Deposito, fecha, monto),
        archivo=MANUAL,
        subido_por=usuario,
        conciliado=None,
    )


@transaction.atomic
def conciliar_manual(
    ficha: Ficha, usuario, *, fecha: date | None = None, descripcion: str = ""
) -> Deposito:
    """Concilia directamente un pago ya validado sin haber subido archivo del banco."""
    ficha = Ficha.objects.select_for_update().get(pk=ficha.pk)
    pago = ficha.pago
    if pago is None:
        raise ValidationError({"ficha": "Esta ficha todavía no está validada."})
    if Deposito.objects.filter(pago=pago).exists():
        raise ValidationError({"detail": YA_SE_CONCILIO})
    dia = fecha or pago.fecha
    texto = (descripcion or "").strip() or f"Conciliación manual · {pago.clave}"
    return Deposito.objects.create(
        fecha=dia,
        monto=pago.monto,
        descripcion=texto[:500],
        orden=siguiente_orden(Deposito, dia, pago.monto),
        archivo=MANUAL_DIRECTO,
        subido_por=usuario,
        pago=pago,
        conciliado=timezone.now(),
        conciliado_por=usuario,
    )


@transaction.atomic
def eliminar_manual(deposito: Deposito) -> None:
    """Borra un depósito capturado a mano mientras no esté conciliado."""
    deposito = Deposito.objects.select_for_update().get(pk=deposito.pk)
    if deposito.archivo not in ARCHIVOS_MANUALES:
        msg = "Los movimientos que vinieron del banco no se eliminan."
        raise ValidationError({"detail": msg})
    if deposito.conciliado is not None or deposito.pago_id is not None:
        raise ValidationError({"detail": "Primero deshaz su conciliación."})
    deposito.delete()


@transaction.atomic
def deshacer(deposito: Deposito) -> bool:
    """Vuelve a quedar por conciliar. Si era manual directo, se elimina."""
    Salida.objects.filter(devuelve=deposito).update(
        devuelve=None, conciliado=None, conciliado_por=None
    )
    if deposito.archivo == MANUAL_DIRECTO:
        Deposito.objects.filter(pk=deposito.pk).delete()
        return True
    Deposito.objects.filter(pk=deposito.pk).update(
        pago=None, concepto="", conciliado=None, conciliado_por=None
    )
    return False


def _candidata(ficha: Ficha, pago: Pago | None = None) -> dict:
    """Lo que se compara con un depósito; con ``pago``, es algo ya validado."""
    return {
        "ficha": ficha,
        "pago": pago,
        "validado": pago and pago.fecha,
        "monto": pago.monto if pago else ficha.monto,
        "folio": pago.clave if pago else ficha.folio_ticket,
        "creada": timezone.localdate(ficha.creada),
        "avisada": ficha.avisada and timezone.localdate(ficha.avisada),
        "matricula": ficha.pagador.matricula,
        "nombre": del_nombre(ficha.pagador.nombre),
    }


def _de_quien(deposito: Deposito, candidatas: list[dict]) -> tuple:
    """La ficha que se propone y por qué; ninguna si hay más de una igual de buena."""
    palabras = palabras_de(deposito)
    dia, monto = deposito.fecha, deposito.monto
    # Lo ya validado solo puede ser este depósito si es del mismo monto.
    posibles = [c for c in candidatas if not c["validado"] or c["monto"] == monto]
    del_monto = [c for c in posibles if c["monto"] == monto]
    iguales = [c for c in del_monto if c["validado"] or c["creada"] <= dia]

    def de_matricula(cuales: list[dict]) -> list[dict]:
        return [c for c in cuales if c["matricula"] and c["matricula"] in palabras]

    for porque, suyas in (
        ("folio", [c for c in posibles if trae(deposito, c["folio"])]),
        ("referencia", [c for c in posibles if trae(deposito, c["ficha"].referencia)]),
        ("matricula", de_matricula(iguales)),
        # Depositó sin ficha y se la hicieron después.
        ("matricula", de_matricula(del_monto)),
        ("nombre", [c for c in iguales if c["nombre"] and c["nombre"] <= palabras]),
        ("validado", [c for c in iguales if c["validado"] == dia]),
        # Lo único que queda de un depósito en ventanilla: el monto y los días.
        (
            "monto",
            [
                c
                for c in iguales
                if not c["validado"] and c["avisada"] and dia <= c["avisada"]
            ],
        ),
    ):
        if len(suyas) == 1:
            return suyas[0]["ficha"].pk, porque
        if suyas:
            return None, "varias"
    return None, ""


def _alumnos_en(depositos: list[Deposito]) -> dict[int, dict]:
    """El alumno cuya matrícula trae cada depósito, tenga o no una ficha por pagar."""
    numeros = {d.pk: {p for p in palabras_de(d) if p.isdecimal()} for d in depositos}
    hallados = dict(
        Alumno.objects.filter(matricula__in=set().union(*numeros.values())).values_list(
            "matricula", "nombre"
        )
    )
    return {
        pk: {"matricula": suyas[0], "nombre": hallados[suyas[0]]}
        for pk, trae_estos in numeros.items()
        if len(suyas := [n for n in trae_estos if n in hallados]) == 1
    }


def _salidas_para(deposito: Deposito, salidas: list[Salida]) -> list[dict]:
    """Con cuáles pudo devolverse: del mismo monto, ese día o después."""
    return [
        {"id": s.pk, "fecha": s.fecha, "descripcion": s.descripcion}
        for s in salidas
        if s.monto == deposito.monto and s.fecha >= deposito.fecha
    ]


def suma(consulta) -> dict:
    """Cuántos son y cuánto suman."""
    datos = consulta.aggregate(n=Count("pk"), total=Sum("monto", default=0))
    return {"pagos": datos["n"], "total": f"{datos['total']:.2f}"}


def _de_ficha(ficha: Ficha, pago: Pago | None = None) -> dict:
    return {
        "id": ficha.pk,
        "alumno": ficha.pagador.nombre,
        "matricula": ficha.pagador.matricula,
        "concepto": ficha.concepto,
        "monto": str(pago.monto if pago else ficha.monto),
        "validado": pago and pago.fecha,
        "clave": pago.clave if pago else "",
    }


def en(desde: date | None = None, hasta: date | None = None) -> Q:
    """Entre esos días, inclusive; sin ellos, todo."""
    return Q(fecha__gte=desde or date.min, fecha__lte=hasta or date.max)


def estado(desde: date | None = None, hasta: date | None = None) -> dict:
    """Cómo va la conciliación de un periodo, por el día del banco."""
    periodo = en(desde, hasta)
    depositos = Deposito.objects.filter(periodo)
    falta = depositos.filter(conciliado=None)
    # Lo apartado se ve siempre, aunque no sea de esas fechas: si no, se olvida.
    apartados = Deposito.objects.filter(conciliado=None).exclude(apartado="")
    devolver_estos = list(apartados.filter(apartado=POR_DEVOLVER))
    sin_dueno = list(apartados.exclude(apartado=POR_DEVOLVER))
    # Un sin identificar sigue buscando dueño: su ficha o su aviso pueden llegar luego.
    libres = [*falta.filter(apartado=""), *sin_dueno]
    sin_banco = (
        Pago.objects.filter(anulado=None, deposito=None)
        .select_related("ficha__alumno", "ficha__tercero")
        .prefetch_related("ficha__renglones__concepto")
        .order_by("-fecha", "pk")
    )
    candidatas = []
    if libres:
        # Quien paga tarde y no avisa se encuentra; las más viejas, en su ficha.
        dias = [d.fecha for d in libres]
        antes, despues = min(dias) - TARDANZA, max(dias) + TARDANZA
        por_validar = (
            Ficha.objects.exclude(pagos__in=Pago.objects.filter(anulado=None))
            .filter(Q(avisada__isnull=False) | Q(vence__date__gte=antes))
            .select_related("alumno", "tercero")
            .prefetch_related("renglones__concepto")
            .order_by(Coalesce("alumno__nombre", "tercero__nombre"), "pk")
        )
        validados = sin_banco.filter(fecha__range=(antes, despues))
        candidatas = [_candidata(f) for f in por_validar]
        candidatas += [_candidata(p.ficha, p) for p in validados]

    propuestas = {d.pk: _de_quien(d, candidatas) for d in libres}
    # Por el puro monto no se sabe cuál es si le queda a más de un depósito.
    veces = Counter(ficha for ficha, _ in propuestas.values())
    for d, (ficha, porque) in propuestas.items():
        if veces[ficha] > 1 and porque in ("validado", "monto"):
            propuestas[d] = (None, "varias")
    alumnos = _alumnos_en([d for d in libres if not propuestas[d.pk][1]])
    salidas = list(
        Salida.objects.filter(
            conciliado=None, monto__in={d.monto for d in devolver_estos}
        )
    )

    def renglon(d: Deposito) -> dict:
        propuesta, porque = propuestas.get(d.pk, (None, ""))
        return {
            "id": d.pk,
            "fecha": d.fecha,
            "monto": str(d.monto),
            "descripcion": d.descripcion,
            "propuesta": propuesta,
            "porque": porque,
            "alumno": alumnos.get(d.pk),
            "apartado": d.apartado,
            "nota": d.nota,
            "manual": d.archivo in ARCHIVOS_MANUALES,
        }

    return {
        "ultimo": Deposito.objects.aggregate(ultimo=Max("fecha"))["ultimo"],
        "banco": suma(depositos),
        "conciliado": suma(depositos.exclude(conciliado=None)),
        "falta": suma(falta.filter(apartado="")),
        "apartado": suma(falta.exclude(apartado="")),
        "validado": suma(sin_banco.filter(periodo)),
        "por_conciliar": [renglon(d) for d in libres if not d.apartado],
        "sin_identificar": [renglon(d) for d in sin_dueno],
        "por_devolver": [
            {**renglon(d), "salidas": _salidas_para(d, salidas)} for d in devolver_estos
        ],
        "fichas": [_de_ficha(c["ficha"], c["pago"]) for c in candidatas],
        "sin_conciliar": [_de_ficha(p.ficha, p) for p in sin_banco.filter(periodo)],
    }
