"""Lo que rodea al armado: qué conviene tener listo, quién lo lanza y cómo va."""

import subprocess  # nosec B404
import sys
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from rest_framework import serializers

from . import horario
from .models import Armado, Clase, Docencia, Grupo, Hora, Materia, Salon, Turno

SE_PERDIO = timedelta(minutes=15)  # tarda unos tres: si pasa tanto, se interrumpió
NOMBRES = 8  # los que se dicen; de los demás, cuántos son


def _error(texto: str):
    return serializers.ValidationError({"non_field_errors": [texto]})


def armandose(armado: Armado | None) -> bool:
    """Si se está armando en este momento."""
    return bool(
        armado
        and armado.empezo
        and (not armado.termino or armado.termino < armado.empezo)
        and armado.empezo > timezone.now() - SE_PERDIO
    )


def tomar(periodo: str) -> Armado:
    """El del semestre, si se puede cambiar; nadie más lo toma mientras tanto."""
    Armado.objects.get_or_create(periodo=periodo)
    armado = Armado.objects.select_for_update().get(periodo=periodo)
    if armandose(armado):
        msg = "El horario se está armando: espera a que termine."
        raise _error(msg)
    if armado.publicado:
        msg = "Ya está publicado: deja de publicarlo para volver a armarlo."
        raise _error(msg)
    return armado


def lanzar(periodo: str, *, sabado: bool) -> None:
    """Lo arma aparte del servidor web, para no detener a nadie."""
    with transaction.atomic():
        armado = tomar(periodo)
        if not Grupo.objects.filter(periodo=periodo).exists():
            msg = "Todavía no hay grupos en este semestre."
            raise _error(msg)
        # Cada uno usa unos 450 MB: dos a la vez no caben en un servidor chico.
        if any(map(armandose, Armado.objects.exclude(pk=armado.pk))):
            msg = "Se está armando el de otro semestre: espera a que termine."
            raise _error(msg)
        armado.sabado, armado.empezo, armado.termino = sabado, timezone.now(), None
        armado.resultado = {}
        armado.save()
    # El semestre ya se revisó: solo puede ser como «2027-2».
    # nosemgrep
    subprocess.Popen(  # noqa: S603  # nosec B603
        [sys.executable, "manage.py", "armar_horario", periodo],
        cwd=settings.BASE_DIR,
        start_new_session=True,
    )


@transaction.atomic
def quitar(periodo: str) -> None:
    """Quita lo que puso el sistema."""
    armado = tomar(periodo)
    horario.quitar_lo_automatico(periodo)
    armado.resultado = {}
    armado.save(update_fields=["resultado"])


@transaction.atomic
def publicar(periodo: str, *, si: bool) -> None:
    """Con esto cada docente ve el suyo; también se puede dejar de publicar."""
    armado, _ = Armado.objects.get_or_create(periodo=periodo)
    if si and armandose(armado):
        msg = "El horario se está armando: espera a que termine."
        raise _error(msg)
    armado.publicado = timezone.now() if si else None
    armado.save(update_fields=["publicado"])


def _unos(quienes: list[str]) -> list[str]:
    """Los primeros, y cuántos más son."""
    de_mas = len(quienes) - NOMBRES
    return quienes[:NOMBRES] + ([f"y {de_mas} más"] if de_mas > 0 else [])


def _aviso(que: str, texto: str, quienes: list[str]) -> list[dict]:
    """Nada, si no hay de quién."""
    quienes = sorted(set(quienes))
    if not quienes:
        return []
    return [{"que": que, "texto": texto, "quienes": _unos(quienes)}]


def sin_completar(periodo: str) -> list[str]:
    """A qué materias de los grupos les falta docente u horas."""
    clases = Clase.objects.filter(grupo__periodo=periodo).annotate(van=Count("horas"))
    faltan = [
        f"{c.materia.nombre} de {c.grupo}"
        for c in clases.select_related("materia", "grupo__plan__carrera")
        if not c.docente_id or c.van < c.materia.horas
    ]
    return _unos(faltan)


def por_revisar(periodo: str, *, sabado: bool) -> list[dict]:
    """Lo que conviene tener antes de armar; nada de esto lo impide."""
    clases = list(
        Clase.objects.filter(grupo__periodo=periodo).select_related(
            "materia", "grupo__plan__carrera", "docente__docencia"
        )
    )
    grupos = {c.grupo_id: c.grupo for c in clases}
    horas: dict[int, int] = {}
    for c in clases:
        horas[c.grupo_id] = horas.get(c.grupo_id, 0) + c.materia.horas
    caben = max((t.hasta - t.desde + 1 for t in Turno.objects.all()), default=0)
    caben *= 6 if sabado else 5
    docencias = list(
        Docencia.objects.select_related("empleado").prefetch_related(
            "materias__materia"
        )
    )
    la_dan: dict = {}  # materia o equivalencia: los docentes que la tienen anotada
    for d in docencias:
        for m in d.materias.all():
            de = m.materia.equivalencia or m.materia_id
            la_dan.setdefault(de, set()).add(d.empleado)
    sin_decir, varios, suyas = [], [], {}
    for c in clases:
        anotados = la_dan.get(c.materia.equivalencia or c.materia_id, set())
        quien = None if c.docente_automatico else c.docente
        if not quien and len(anotados) == 1:
            [quien] = anotados
        if quien:
            suyas[quien] = suyas.get(quien, 0) + c.materia.horas
        else:
            (varios if anotados else sin_decir).append(c.materia.nombre)
    repetidas = horario.repetidas(periodo)
    dicho = {d.empleado: d for d in docencias}
    con_lab = set(
        Materia.objects.filter(laboratorios__activo=True).values_list("pk", flat=True)
    )
    callados = [
        e.nombre
        for e in suyas
        if not (d := dicho.get(e)) or not (d.no_puede or d.prefiere)
    ]
    pasados = [
        f"{e.nombre}, {lleva} h de {d.horas_maximas}"
        for e, h in suyas.items()
        if (d := dicho.get(e))
        and d.horas_maximas
        and (lleva := h - repetidas[e.pk]) > d.horas_maximas
    ]
    no_puede = {d.empleado_id: d.no_puede for d in docencias}
    a_deshoras = [
        f"{h.clase.docente.nombre} con {h.clase.grupo}"
        for h in Hora.objects.filter(
            clase__grupo__periodo=periodo, clase__docente__in=no_puede
        ).select_related("clase__docente", "clase__grupo__plan__carrera")
        if h.dia * 100 + h.numero in no_puede[h.clase.docente_id]
    ]
    aulas = Salon.objects.filter(activo=True, tipo=Salon.Tipo.AULA)
    sin_aulas = [] if aulas.exists() else ["Las horas quedarían sin salón."]
    return [
        *_aviso(
            "materias",
            "Falta decir quién da estas materias: quedarían sin docente",
            sin_decir,
        ),
        *_aviso(
            "varios",
            "Estas materias las dan varios: di en cada grupo quién",
            varios,
        ),
        *_aviso("maximas", "Estos docentes llevan más horas de las que dan", pasados),
        *_aviso(
            "grupos",
            "No se sabe cuántos alumnos se esperan en estos grupos",
            [str(g) for g in grupos.values() if not g.alumnos],
        ),
        *_aviso(
            "turnos",
            "A estos grupos no les alcanza un turno: tendrían clases antes o después",
            [str(g) for pk, g in grupos.items() if caben and horas[pk] > caben],
        ),
        *_aviso(
            "laboratorios",
            "Estas prácticas no dicen en qué laboratorio son: irían en un aula",
            [
                f"{c.materia.nombre} de {c.grupo.plan.carrera.siglas}"
                for c in clases
                if c.materia.horas_practica and c.materia_id not in con_lab
            ],
        ),
        *_aviso(
            "horas",
            "Estos docentes no han dicho a qué horas pueden: les toca cualquiera",
            callados,
        ),
        *_aviso(
            "deshoras",
            "Estas clases ya están puestas a horas en que su docente no puede",
            a_deshoras,
        ),
        *_aviso("salones", "Todavía no hay aulas", sin_aulas),
        *_aviso(
            "lugares",
            "No se sabe cuántos caben en estas aulas",
            list(aulas.filter(lugares=None).values_list("nombre", flat=True)),
        ),
    ]
