"""Lo que deben los alumnos: cargarlo, cobrarlo y saber quién va al corriente.

Se cobra por ciclo (enero – junio 2027), no por el semestre en que va cada quien: a
quien repite o lleva más semestres que su plan también le toca, una vez por ciclo.

Un adeudo no es una ficha: la ficha vence a los días y el adeudo se queda hasta que se
paga o se cancela. Al pagarse una ficha, quedan pagados los adeudos que cobra; si su
concepto acepta parcialidades, cada una es una ficha y se descuenta de lo que falta.
"""

import re
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Count, Exists, F, Min, OuterRef, Subquery, Sum
from django.utils import timezone
from rest_framework.serializers import ValidationError

from acceso.bitacora import anotar
from acceso.modulos import encendidos
from constancias.empleados import MachoteInvalidoError, recortar, tabla
from constancias.models import Alumno
from constancias.padron import _sin_acentos, _texto
from constancias.pdf import texto_de
from constancias.periodos import anterior, leer_semestre, semestre_de, siguiente

from .models import (
    DESHECHO,
    Adeudo,
    Concepto,
    CuentaRevisada,
    Ficha,
    Renglon,
    perfil_de,
)
from .services import MONTO_MAXIMO, crear_ficha, fin_de

# (título de la columna, campo, ancho, formato de Excel)
# Matrícula y ciclo van como texto: Excel quita ceros y hace fecha de «2026-2».
COLUMNAS = (
    ("Matrícula", "matricula", 14, "@"),
    ("Concepto", "concepto", 34, "General"),
    ("Ciclo", "semestre", 26, "@"),
    ("Detalle", "detalle", 34, "General"),
    ("Monto", "monto", 12, "0.00"),
)
OPCIONALES = ("detalle", "monto")
SEMESTRES_QUE_SE_OFRECEN = 16  # ocho años; los de antes, por Excel
MAXIMO_EN_FICHA = 15
CENTAVOS = Decimal("0.01")
YA_NO_ES_ALUMNO = "Ya no es alumno"
# Lo demás es condonar, y eso solo lo hace el administrador.
MOTIVOS_PARA_QUITAR = (YA_NO_ES_ALUMNO, "Pidió su baja", "Se cargó por error")
# Al padrón del ciclo siguen llegando alumnos unas semanas después de que empieza.
MESES_DE_INICIO = (1, 2, 3, 8, 9, 10)
# Con qué palabra se llama ese cobro en el catálogo, y cómo quedó quien lo debe.
CAMBIOS = {"baja": Alumno.Estado.BAJA, "reingreso": Alumno.Estado.ACTIVO}
MEDIO_ANIO = timedelta(days=180)
PARA_DESHACER = timedelta(days=7)


def por_cargar() -> str:
    """El ciclo que toca cobrar: desde mes y medio antes, ya es el que viene."""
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
        .annotate(total=Sum(F("monto") - F("cubierto")))
        .values("total")
    )
    return Alumno.objects.annotate(
        debe=Subquery(suyo),
        revisado=Exists(CuentaRevisada.objects.filter(alumno=OuterRef("pk"))),
    )


def filtrar(qs, estado: str, cobro: str = ""):
    """Quién debe, quién va al corriente y a quién falta revisarle lo de antes.

    ``cobro`` («2027-1,3»: ciclo y concepto) deja a los que deben justo ese.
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
    """Cuánto nos deben, quiénes, y cómo va cada cobro, del ciclo más nuevo atrás."""
    # Se suma aquí: en la base, lo cubierto se calcularía una vez por cada columna.
    grupos = defaultdict(lambda: [0, 0, Decimal(0), Decimal(0)])
    for semestre, concepto, nombre, monto, cubierto, cancelado in (
        Adeudo.objects.con_cubierto()
        .order_by("-semestre", "concepto__nombre")
        .values_list(
            "semestre", "concepto", "concepto__nombre", "monto", "cubierto", "cancelado"
        )
    ):
        # De lo cancelado solo cuenta lo que ya se había pagado.
        if cancelado and not cubierto:
            continue
        g = grupos[semestre, concepto, nombre]
        g[2] += cubierto
        if not cancelado:
            g[0] += 1
            g[1] += cubierto >= monto
            g[3] += max(monto - cubierto, 0)  # lo de más no baja lo que deben otros
    cobros = [
        {
            "cobro": f"{semestre},{concepto}",
            "nombre": f"{nombre}, {texto_de(semestre).lower()}",
            "cargados": g[0],
            "pagados": g[1],
            "pagado": f"{g[2]:.2f}",
            "falta": f"{g[3]:.2f}",
        }
        for (semestre, concepto, nombre), g in grupos.items()
    ]
    return {
        "por_cobrar": f"{sum((g[3] for g in grupos.values()), Decimal(0)):.2f}",
        **{
            estado: filtrar(cuentas(), estado).count()
            for estado in ("deben", "al_corriente", "sin_revisar")
        },
        "cuota": Concepto.objects.filter(activo=True, cada_ciclo=True)
        .values("nombre", "dias_para_pagar")
        .first(),
        "ya_no_son_alumnos": de_quien_ya_no_es_alumno().count(),
        "sin_su_cobro": {
            palabra: list(sin_su_cobro(palabra).values("matricula", "nombre"))
            for palabra in CAMBIOS
        },
        "cobros": cobros,
    }


def _llave(a) -> tuple:
    """Lo que hace que dos adeudos sean el mismo."""
    return a.alumno_id, a.concepto_id, a.semestre, a.detalle.upper()


def _cargar(nuevos: list[Adeudo], ya: set[tuple]) -> dict[str, int]:
    """Los que faltan; el que ya se cargó, pagó o canceló no se repite."""
    faltan = {_llave(a): a for a in nuevos if _llave(a) not in ya}
    # La misma hora en todos dice que se cargaron juntos: así se pueden deshacer.
    ahora = timezone.now()
    for a in faltan.values():
        a.cargado = ahora
    # Si dos personas cargan lo mismo a la vez, queda uno.
    Adeudo.objects.bulk_create(faltan.values(), ignore_conflicts=True)
    return {"nuevos": len(faltan), "ya_estaban": len(nuevos) - len(faltan)}


def faltan_de_cargar(concepto: Concepto, semestre: str):
    """Los alumnos activos a quienes todavía no se les carga ese cobro."""
    ya = Adeudo.objects.sin_deshechos().filter(
        alumno=OuterRef("pk"), concepto=concepto, semestre=semestre
    )
    return Alumno.objects.filter(~Exists(ya), estado=Alumno.Estado.ACTIVO)


def _a_cada_uno(usuario, alumnos, concepto: Concepto, **cobro) -> int:
    """Lo mismo a todos ellos, al precio de hoy."""
    nuevos = [
        Adeudo(
            alumno=alumno,
            concepto=concepto,
            monto=concepto.precio,
            cargado_por=usuario,
            **cobro,
        )
        for alumno in alumnos
    ]
    return _cargar(nuevos, set())["nuevos"]


@transaction.atomic
def cargar_a_todos(usuario, concepto: Concepto, semestre: str) -> int:
    """La cuota del semestre, a cada alumno activo que no la tenga."""
    faltan = faltan_de_cargar(concepto, semestre)
    return _a_cada_uno(usuario, faltan, concepto, semestre=semestre)


def de_la_lista(matriculas: str, **cobro) -> tuple[list[Alumno], int]:
    """A quiénes de esa lista les falta ese cobro, y cuántos ya lo tenían.

    La lista se pega como venga: solo se leen los números.
    """
    todas = _por_matricula()
    suyas = list(dict.fromkeys(re.findall(r"\d+", matriculas)))
    msg = "" if suyas else "Pega al menos una matrícula."
    if raras := [m for m in suyas if m not in todas]:
        otras = f" y {len(raras) - 10} más" if len(raras) > 10 else ""  # noqa: PLR2004
        msg = f"No hay ningún alumno con: {', '.join(raras[:10])}{otras}."
    if msg:
        raise ValidationError({"matriculas": msg})
    alumnos = Alumno.objects.filter(pk__in={todas[m] for m in suyas})
    detalle = cobro.pop("detalle")
    ya = Adeudo.objects.sin_deshechos().filter(**cobro, detalle__iexact=detalle)
    faltan = list(alumnos.exclude(pk__in=ya.values("alumno")).order_by("nombre"))
    return faltan, alumnos.count() - len(faltan)


@transaction.atomic
def cargar_a_varios(usuario, matriculas: str, **cobro) -> int:
    """Lo mismo a los de una lista: los que llevaron una quinta de esa materia."""
    faltan, _ = de_la_lista(matriculas, **cobro)
    return _a_cada_uno(usuario, faltan, **cobro)


def cobrar_el_ciclo() -> dict[str, int]:
    """Al empezar, su cuota a cada activo que no la tenga; el resto del año, nada."""
    hoy = timezone.localdate()
    cargadas = {}
    if hoy.month not in MESES_DE_INICIO or "pagos" not in encendidos():
        return cargadas
    for cuota in Concepto.objects.filter(activo=True, cada_ciclo=True):
        cobro = {"concepto": cuota, "semestre": semestre_de(hoy)}
        if nuevos := cargar_a_todos(None, **cobro):
            nombre = str(Adeudo(**cobro))
            cargadas[nombre] = nuevos
            anotar("Sistema", "Cargó la cuota del ciclo", nombre, f"{nuevos} en total")
    return cargadas


def cuotas_vencidas(alumno: Alumno) -> list[str]:
    """Las cuotas internas que no pagó a tiempo: así no se le da otro servicio.

    Las de ciclos pasados, y la de este cuando se le acaba el plazo.
    """
    if "pagos" not in encendidos():
        return []
    hoy = timezone.localdate()
    suyas = alumno.adeudos.por_cobrar().filter(concepto__cada_ciclo=True)
    return [
        str(a)
        for a in suyas.select_related("concepto")
        if a.semestre < semestre_de(hoy) or (a.limite and a.limite < hoy)
    ]


def lo_que_debe(alumno: Alumno) -> list[str]:
    """Todo, venza cuando venza; lo que está en revisión todavía cuenta."""
    return [str(a) for a in alumno.adeudos.por_cobrar().select_related("concepto")]


def exigir_cuotas(alumno: Alumno) -> None:
    """Antes de darle un servicio: que no tenga ninguna cuota interna vencida."""
    if debe := cuotas_vencidas(alumno):
        msg = f"Debe {'; '.join(debe)}. Hasta que lo pague no se le da otro servicio."
        raise ValidationError({"matricula": msg})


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
            mal.append("escribe el ciclo como 2026-2")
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
    suyos = {a.alumno_id for a in nuevos}
    ya = Adeudo.objects.sin_deshechos().filter(alumno__in=suyos)
    return _cargar(nuevos, {_llave(a) for a in ya})


def _por_deshacer(usuario):
    """Lo que él cargó en la última semana (el administrador, lo de todos).

    A quien ya tiene su ficha no se le toca: puede traerla en la mano para pagarla.
    """
    con_ficha = Renglon.objects.filter(adeudo=OuterRef("pk"))
    suyos = Adeudo.objects.filter(
        ~Exists(con_ficha),
        cancelado=None,
        cargado_por__isnull=False,
        cargado__gte=timezone.now() - PARA_DESHACER,
    )
    return suyos if usuario.is_staff else suyos.filter(cargado_por=usuario)


def cargas(usuario) -> list[dict]:
    """Lo que se cargó a varios de una vez y todavía se puede deshacer."""
    juntos = list(
        _por_deshacer(usuario)
        .values("cargado", por=F("cargado_por__username"))
        .annotate(
            alumnos=Count("alumno", distinct=True),
            total=Sum("monto"),
            uno=Min("pk"),
            cobros=Count("concepto", distinct=True)
            + Count("semestre", distinct=True)
            + Count("detalle", distinct=True),
        )
        .filter(alumnos__gt=1)
        .order_by("-cargado")
    )
    unos = Adeudo.objects.select_related("concepto").in_bulk(c["uno"] for c in juntos)
    return [
        {
            "cargado": c["cargado"],
            "por": c["por"],
            "alumnos": c["alumnos"],
            "total": f"{c['total']:.2f}",
            # Uno de cada cosa: a todos se les cargó lo mismo.
            "nombre": str(unos[c["uno"]])
            if c["cobros"] == 3
            else "Varios, de un Excel",  # noqa: PLR2004
        }
        for c in juntos
    ]


@transaction.atomic
def deshacer(usuario, cargado) -> int:
    """Se equivocaron de lista o de precio: queda como si no se hubiera cargado."""
    suyos = _por_deshacer(usuario).filter(cargado=cargado)
    # Como al hacer una ficha: si alguien la está haciendo, se espera y ya no se quita.
    alumnos = Alumno.objects.filter(pk__in=suyos.values("alumno")).order_by("pk")
    list(alumnos.select_for_update().values_list("pk"))
    quitados = suyos.update(
        cancelado=timezone.now(), cancelado_por=usuario, motivo=DESHECHO
    )
    if not quitados:
        msg = "Eso ya se deshizo, o todos tienen su ficha. Vuelve a cargar la página."
        raise ValidationError({"detail": msg})
    return quitados


@transaction.atomic
def cancelar(adeudo: Adeudo, usuario, motivo: str, *, condonado=False) -> None:
    """No lo debía, o la dirección se lo condona; el registro se conserva."""
    adeudo = Adeudo.objects.select_for_update().get(pk=adeudo.pk)
    if adeudo.cancelado or not _sin_pagar(adeudo):
        msg = "No se puede: ya se quitó, está pagado o su pago está en revisión."
        raise ValidationError({"detail": msg})
    adeudo.cancelado, adeudo.cancelado_por = timezone.now(), usuario
    adeudo.motivo, adeudo.condonado = motivo, condonado
    adeudo.save(update_fields=["cancelado", "cancelado_por", "motivo", "condonado"])


def _sin_pagar(adeudo: Adeudo) -> bool:
    """Ni pagado ni avisado: nadie ha dicho que ya dio lo que falta."""
    return adeudo.ficha is None or adeudo.ficha.situacion == "por_pagar"


def de_quien_ya_no_es_alumno():
    """Las cuotas de un ciclo que no cursan: se les cargaron antes de saberlo.

    Ya avanzado el ciclo, el que está en curso sí lo cursaron.
    """
    hoy = timezone.localdate()
    desde = semestre_de(hoy)
    if hoy.month not in MESES_DE_INICIO:
        desde = siguiente(desde)
    cuotas = Adeudo.objects.por_cobrar().filter(
        concepto__cada_ciclo=True, semestre__gte=desde
    )
    return cuotas.exclude(alumno__estado=Alumno.Estado.ACTIVO)


@transaction.atomic
def quitar_a_quien_ya_no_es_alumno(usuario) -> int:
    """Todas de una vez, menos las que ya avisaron que pagaron."""
    cuotas = de_quien_ya_no_es_alumno().prefetch_related("renglones__ficha__pagos")
    quitar = [a for a in cuotas if _sin_pagar(a)]
    for adeudo in quitar:
        cancelar(adeudo, usuario, YA_NO_ES_ALUMNO)
    return len(quitar)


def sin_su_cobro(palabra: str):
    """Quien causó baja o reingresó en el último medio año y no tiene ese cobro.

    También cuenta el de hasta medio año antes: la baja se paga al pedirla, y el padrón
    lo dice después. Si se le quitó o condonó, alguien ya lo decidió.
    """
    suyo = Adeudo.objects.sin_deshechos().filter(
        alumno=OuterRef("pk"),
        concepto__nombre__icontains=palabra,
        cargado__date__gte=OuterRef("cambio") - MEDIO_ANIO,
    )
    return Alumno.objects.filter(
        ~Exists(suyo),
        estado=CAMBIOS[palabra],
        cambio__gt=timezone.localdate() - MEDIO_ANIO,
    ).order_by("nombre")


def cuotas_por_ciclo() -> tuple[list[str], list[tuple[Alumno, dict[str, str]]]]:
    """El histórico: los ciclos, y cómo quedó cada alumno en cada uno."""
    cuotas = (
        Adeudo.objects.sin_deshechos()
        .filter(concepto__cada_ciclo=True)
        .select_related("alumno")
        .prefetch_related("renglones__ficha__pagos")
        # Si se quitó y se volvió a cargar, vale la última.
        .order_by("alumno__nombre", "alumno_id", "id")
    )
    todos, suyos = set(), {}
    for a in cuotas:
        todos.add(a.semestre)
        suyos.setdefault(a.alumno, {})[a.semestre] = (
            f"Pagada el {a.ficha.pago.fecha:%d/%m/%Y}"
            if a.situacion == "pagado"
            else {"condonado": "Condonada", "cancelado": a.motivo}.get(
                a.situacion, "Debe"
            )
        )
    return sorted(todos), list(suyos.items())


@transaction.atomic
def hacer_ficha(
    alumno: Alumno,
    adeudos: list[int],
    usuario=None,
    *,
    montos: dict[str, Decimal] | None = None,
) -> Ficha:
    """Con lo que debe; sin ``usuario``, se la hace el alumno en su página.

    ``montos`` dice, por adeudo, cuánto se paga hoy si no es todo lo que falta.
    """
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
    pagar = {a: (montos or {}).get(str(a.pk), a.saldo) for a in suyos}
    for a, monto in pagar.items():
        if monto > a.saldo:
            msg = msg or f"De «{a}» solo falta ${a.saldo:,.2f}."
        elif monto < a.saldo and not a.concepto.en_parcialidades:
            msg = msg or f"«{a}» se paga completo: ${a.saldo:,.2f}."
    if msg:
        raise ValidationError({"adeudos": msg})
    ficha = crear_ficha(
        usuario,
        tipo=perfil_de(alumno),
        alumno=alumno,
        renglones=[
            {
                "concepto": a.concepto,
                "cantidad": 1,
                "precio": monto,
                "adeudo": a,
                "detalle": a.de if monto == a.monto else f"{a.de}, parcialidad",
            }
            for a, monto in pagar.items()
        ],
    )
    if usuario is None:  # la hizo él: no hay nada que revisar
        ficha.revisada = ficha.creada
    # La de la cuota sirve todo su plazo: no hay que hacerle otra a los tres días.
    limites = [fin_de(a.limite) for a in suyos if a.limite]
    ficha.vence = max([ficha.vence, *limites])
    ficha.save(update_fields=["revisada", "vence"])
    return ficha


def cuotas_en_plazo() -> list[Adeudo]:
    """Las de los activos que se pueden pagar a tiempo y nadie ha avisado que pagó."""
    hoy = timezone.localdate()
    cuotas = (
        Adeudo.objects.por_cobrar()
        .filter(
            concepto__cada_ciclo=True,
            semestre__gte=semestre_de(hoy),
            alumno__estado=Alumno.Estado.ACTIVO,
        )
        .select_related("alumno", "concepto")
        .prefetch_related("renglones__ficha__pagos")
        .order_by("alumno__semestre", "alumno__nombre", "pk")
    )
    return [a for a in cuotas if a.limite and a.limite >= hoy and _sin_pagar(a)]


def fichas_por_carrera() -> list[dict]:
    """Cuántos faltan de pagar su cuota en cada una, y cuántos ya tienen su ficha."""
    cuantos = defaultdict(lambda: [0, 0])
    for a in cuotas_en_plazo():
        cuantos[a.alumno.carrera][0] += 1
        cuantos[a.alumno.carrera][1] += a.ficha is not None
    return [
        {"carrera": carrera, "faltan": faltan, "con_ficha": con_ficha}
        for carrera, (faltan, con_ficha) in sorted(cuantos.items())
    ]


@transaction.atomic
def fichas_de_la_cuota(usuario, carrera: str, *, todas: bool) -> list[Ficha]:
    """Se la hace a quien no la tiene; con ``todas``, también da la que ya tenían."""
    return [
        a.ficha or hacer_ficha(a.alumno, [a.pk], usuario)
        for a in cuotas_en_plazo()
        if a.alumno.carrera == carrera and (todas or not a.ficha)
    ]


@transaction.atomic
def poner_plazo(dias: int) -> None:
    """Vale también para la cuota ya cargada y, si son más días, para su ficha."""
    Concepto.objects.filter(cada_ciclo=True).update(dias_para_pagar=dias)
    duran_mas = []
    for a in cuotas_en_plazo():
        # La que ya venció vuelve a servir: es la hoja que el alumno tiene en la mano.
        vencidas = (
            r.ficha
            for r in reversed(a.renglones.all())
            if r.ficha.situacion == "vencida" and r.ficha.monto == a.monto
        )
        ficha = a.ficha or next(vencidas, None)
        if ficha and ficha.vence < fin_de(a.limite):
            ficha.vence = fin_de(a.limite)
            duran_mas.append(ficha)
    Ficha.objects.bulk_update(duran_mas, ["vence"])


def revisar(usuario, alumnos) -> int:
    """Lo que debían de antes ya está cargado: los que no tienen nada, no debían."""
    faltan = alumnos.filter(cuenta_revisada=None)
    return len(
        CuentaRevisada.objects.bulk_create(
            (CuentaRevisada(alumno=a, revisada_por=usuario) for a in faltan),
            ignore_conflicts=True,
        )
    )
