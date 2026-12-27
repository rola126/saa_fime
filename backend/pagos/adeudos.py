"""Lo que deben los alumnos: cargarlo, cobrarlo y saber quién va al corriente.

Un adeudo no es una ficha: la ficha vence a los días y el adeudo se queda hasta que se
paga o se cancela. Al pagarse una ficha, quedan pagados los adeudos que cobra.
"""

from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Subquery, Sum
from django.utils import timezone
from rest_framework.serializers import ValidationError

from constancias.empleados import MachoteInvalidoError, recortar, tabla
from constancias.models import Alumno
from constancias.padron import _sin_acentos, _texto
from constancias.periodos import (
    anterior,
    leer_semestre,
    semestre_de,
    siguiente,
    texto_de,
)

from .models import Adeudo, Concepto, CuentaRevisada, Ficha, TipoPersona
from .services import MONTO_MAXIMO, crear_ficha

# (título de la columna, campo, ancho, formato de Excel)
# Matrícula y semestre van como texto: Excel quita ceros y hace fecha de «2026-2».
COLUMNAS = (
    ("Matrícula", "matricula", 14, "@"),
    ("Concepto", "concepto", 34, "General"),
    ("Semestre", "semestre", 26, "@"),
    ("Detalle", "detalle", 34, "General"),
    ("Monto", "monto", 12, "0.00"),
)
OPCIONALES = ("detalle", "monto")
SEMESTRES_QUE_SE_OFRECEN = 16  # ocho años; los de antes, por Excel
MAXIMO_EN_FICHA = 15
CENTAVOS = Decimal("0.01")


def por_cargar() -> str:
    """El semestre que toca cobrar: desde mes y medio antes, ya es el que viene."""
    return semestre_de(timezone.localdate() + timedelta(days=45))


def semestres() -> list[str]:
    """Del que viene hacia atrás."""
    todos = [siguiente(semestre_de(timezone.localdate()))]
    while len(todos) < SEMESTRES_QUE_SE_OFRECEN:
        todos.append(anterior(todos[-1]))
    return todos


def cuentas():
    """Los alumnos con cuánto deben (``None`` si nada) y si ya se revisó lo de antes."""
    suyo = (
        Adeudo.objects.por_cobrar()
        .filter(alumno=OuterRef("pk"))
        .order_by()
        .values("alumno")
        .annotate(total=Sum("monto"))
        .values("total")
    )
    return Alumno.objects.annotate(
        debe=Subquery(suyo),
        revisado=Exists(CuentaRevisada.objects.filter(alumno=OuterRef("pk"))),
    )


def filtrar(qs, estado: str, cobro: str = ""):
    """Quién debe, quién va al corriente y a quién falta revisarle lo de antes.

    ``cobro`` («2027-1,3»: semestre y concepto) deja a los que deben justo ese.
    """
    if cobro:
        semestre, _, concepto = cobro.partition(",")
        ese = Adeudo.objects.por_cobrar().filter(
            alumno=OuterRef("pk"),
            semestre=semestre,
            concepto=concepto if concepto.isdecimal() else 0,
        )
        return qs.filter(Exists(ese))
    activos = qs.filter(estado=Alumno.Estado.ACTIVO)
    return {
        "deben": qs.filter(debe__isnull=False),
        "al_corriente": activos.filter(debe=None, revisado=True),
        "sin_revisar": activos.filter(revisado=False),
    }.get(estado, qs)


def resumen() -> dict:
    """Cuánto nos deben, quiénes, y cómo va cada cobro, del semestre más nuevo atrás."""
    por = ("semestre", "concepto", "concepto__nombre")
    cuenta = {"n": Count("pk"), "total": Sum("monto")}
    cargado = Adeudo.objects.filter(cancelado=None).values(*por).annotate(**cuenta)
    pagado = {
        (f["semestre"], f["concepto"]): f
        for f in cargado.filter(pk__in=Adeudo.objects.pagados()).order_by()
    }
    nada = {"n": 0, "total": Decimal(0)}
    cobros = [
        {
            "cobro": f"{f['semestre']},{f['concepto']}",
            "nombre": f"{f['concepto__nombre']}, {texto_de(f['semestre']).lower()}",
            "cargados": f["n"],
            "pagados": ya["n"],
            "pagado": f"{ya['total']:.2f}",
            "falta": f"{f['total'] - ya['total']:.2f}",
        }
        for f in cargado.order_by("-semestre", "concepto__nombre")
        for ya in [pagado.get((f["semestre"], f["concepto"]), nada)]
    ]
    total = Adeudo.objects.por_cobrar().aggregate(t=Sum("monto", default=0))["t"]
    return {
        "por_cobrar": f"{total:.2f}",
        **{
            estado: filtrar(cuentas(), estado).count()
            for estado in ("deben", "al_corriente", "sin_revisar")
        },
        "cobros": cobros,
    }


def _llave(a) -> tuple:
    """Lo que hace que dos adeudos sean el mismo."""
    return a.alumno_id, a.concepto_id, a.semestre, a.detalle.upper()


def _cargar(nuevos: list[Adeudo], ya: set[tuple]) -> dict[str, int]:
    """Los que faltan; el que ya se cargó, pagó o canceló no se repite."""
    faltan = {_llave(a): a for a in nuevos if _llave(a) not in ya}
    # Si dos personas cargan lo mismo a la vez, queda uno.
    Adeudo.objects.bulk_create(faltan.values(), ignore_conflicts=True)
    return {"nuevos": len(faltan), "ya_estaban": len(nuevos) - len(faltan)}


def faltan_de_cargar(concepto: Concepto, semestre: str):
    """Los alumnos activos a quienes todavía no se les carga ese cobro."""
    ya = Adeudo.objects.filter(
        alumno=OuterRef("pk"), concepto=concepto, semestre=semestre
    )
    return Alumno.objects.filter(~Exists(ya), estado=Alumno.Estado.ACTIVO)


@transaction.atomic
def cargar_a_todos(usuario, concepto: Concepto, semestre: str) -> int:
    """La cuota del semestre, a cada alumno activo que no la tenga."""
    nuevos = [
        Adeudo(
            alumno=alumno,
            concepto=concepto,
            semestre=semestre,
            monto=concepto.precio,
            cargado_por=usuario,
        )
        for alumno in faltan_de_cargar(concepto, semestre)
    ]
    return _cargar(nuevos, set())["nuevos"]


def cargar(usuario, **datos) -> Adeudo:
    """Uno, a un alumno."""
    adeudo = Adeudo(cargado_por=usuario, **datos)
    iguales = Adeudo.objects.filter(
        alumno=adeudo.alumno, concepto=adeudo.concepto, semestre=adeudo.semestre
    )
    if iguales.filter(detalle__iexact=adeudo.detalle, cancelado=None).exists():
        msg = "Ya se le había cargado. Si es otro, di en el detalle de qué es."
        raise ValidationError({"detalle": msg})
    adeudo.save()
    return adeudo


def _monto(celda, concepto: Concepto) -> Decimal | None:
    """El de la celda o, vacía, el del catálogo; ``None`` si no es un monto."""
    texto = _texto(celda).replace("$", "").replace(",", "").strip()
    if not texto:
        return concepto.precio
    try:
        monto = Decimal(texto).quantize(CENTAVOS)
    except InvalidOperation:
        return None
    return monto if 1 <= monto <= MONTO_MAXIMO else None


def _por_matricula() -> dict[str, int]:
    """También sin los ceros de la izquierda, que Excel quita."""
    todas = dict(Alumno.objects.values_list("matricula", "pk"))
    return {m.lstrip("0"): pk for m, pk in todas.items()} | todas


@transaction.atomic
def importar(usuario, contenido: bytes) -> dict[str, int]:
    """Un adeudo por renglón; si alguno está mal no se carga ninguno."""
    filas, titulos, columnas = tabla(contenido, COLUMNAS, OPCIONALES)
    alumnos = _por_matricula()
    conceptos = {
        _sin_acentos(c.nombre): c
        for c in Concepto.objects.filter(activo=True, en_cuenta=True)
    }
    nuevos, errores = [], []
    for numero, fila in enumerate(filas[titulos + 1 :], start=titulos + 2):
        crudo = {c: fila[i] if i < len(fila) else None for c, i in columnas.items()}
        if not any(_texto(v) for v in crudo.values()):
            continue
        alumno = alumnos.get(_texto(crudo["matricula"]))
        concepto = conceptos.get(_sin_acentos(_texto(crudo["concepto"])))
        semestre = leer_semestre(crudo["semestre"])
        detalle = _texto(crudo.get("detalle"))
        monto = concepto and _monto(crudo.get("monto"), concepto)
        mal = []
        if alumno is None:
            mal.append("no hay ningún alumno con esa matrícula")
        if concepto is None:
            mal.append("ese concepto no es de los que se cargan en la cuenta")
        elif monto is None:
            mal.append("revisa el monto")
        if not semestre:
            mal.append("escribe el semestre como 2026-2")
        if len(detalle) > 100:  # noqa: PLR2004
            mal.append("el detalle pasa de 100 letras")
        if mal:
            errores.append(f"Fila {numero}: {'; '.join(mal)}.")
            continue
        nuevos.append(
            Adeudo(
                alumno_id=alumno,
                concepto=concepto,
                semestre=semestre,
                detalle=detalle,
                monto=monto,
                cargado_por=usuario,
            )
        )
    if errores:
        raise MachoteInvalidoError(recortar(errores))
    if not nuevos:
        raise MachoteInvalidoError(["El archivo no trae ningún adeudo."])
    ya = Adeudo.objects.filter(alumno__in={a.alumno_id for a in nuevos})
    return _cargar(nuevos, {_llave(a) for a in ya})


@transaction.atomic
def cancelar(adeudo: Adeudo, usuario, motivo: str) -> None:
    """No lo debía o quedó exento; el registro se conserva."""
    adeudo = Adeudo.objects.select_for_update().get(pk=adeudo.pk)
    ficha = adeudo.ficha
    if adeudo.cancelado or (ficha and ficha.situacion != "por_pagar"):
        msg = "No se puede: ya está cancelado, pagado o su pago está en revisión."
        raise ValidationError({"detail": msg})
    adeudo.cancelado, adeudo.cancelado_por = timezone.now(), usuario
    adeudo.motivo = motivo
    adeudo.save(update_fields=["cancelado", "cancelado_por", "motivo"])


@transaction.atomic
def hacer_ficha(alumno: Alumno, adeudos: list[int], usuario=None) -> Ficha:
    """Con lo que debe; sin ``usuario``, se la hace el alumno en su página."""
    # Dos a la vez no hacen dos fichas de lo mismo.
    alumno = Alumno.objects.select_for_update().get(pk=alumno.pk)
    suyos = list(
        Adeudo.objects.filter(alumno=alumno, pk__in=adeudos)
        .select_related("concepto")
        .prefetch_related("renglones__ficha__pagos")
    )
    msg = ""
    if not suyos or len(suyos) != len(set(adeudos)):
        msg = "Elige qué se va a pagar."
    elif len(suyos) > MAXIMO_EN_FICHA:
        msg = f"En una ficha caben {MAXIMO_EN_FICHA}: haz varias."
    elif any(a.situacion != "por_cobrar" for a in suyos):
        msg = "Algo de eso ya tiene ficha, está pagado o se canceló. Vuelve a abrirlo."
    if msg:
        raise ValidationError({"adeudos": msg})
    egresado = alumno.estado == Alumno.Estado.EGRESADO
    ficha = crear_ficha(
        usuario,
        tipo=TipoPersona.EXALUMNO if egresado else TipoPersona.ALUMNO,
        alumno=alumno,
        renglones=[
            {
                "concepto": a.concepto,
                "cantidad": 1,
                "precio": a.monto,
                "adeudo": a,
                "detalle": a.de,
            }
            for a in suyos
        ],
    )
    if usuario is None:  # la hizo él: no hay nada que revisar
        ficha.revisada = ficha.creada
        ficha.save(update_fields=["revisada"])
    return ficha


def revisar(usuario, alumnos) -> int:
    """Lo que debían de antes ya está cargado: los que no tienen nada, no debían."""
    faltan = alumnos.filter(cuenta_revisada=None)
    return len(
        CuentaRevisada.objects.bulk_create(
            (CuentaRevisada(alumno=a, revisada_por=usuario) for a in faltan),
            ignore_conflicts=True,
        )
    )
