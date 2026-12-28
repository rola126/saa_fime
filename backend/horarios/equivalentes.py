"""Materias equivalentes: la misma, dada en los planes de varias carreras.

El sistema propone las que se llaman igual en otro plan y una persona dice si de verdad
son la misma; las que no se llaman igual se juntan a mano. Las juntas comparten el mismo
``Materia.equivalencia``, y hay solo una de cada plan.
"""

import re
import uuid
from collections import Counter

from django.db import transaction
from django.db.models import Q
from rest_framework import serializers

from constancias.padron import _sin_acentos

from .models import Clase, Grupo, Materia

_ROMANOS = {
    r: str(n)
    for n, r in enumerate(
        ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"), start=1
    )
}


def _como(nombre: str) -> str:
    """Para comparar: sin acentos ni signos, y «Física II» como «FISICA 2»."""
    palabras = re.findall(r"[A-ZÑ0-9]+", _sin_acentos(nombre))
    return " ".join(_ROMANOS.get(p, p) for p in palabras)


def _materias():
    return Materia.objects.select_related("plan__carrera").order_by(
        "plan__carrera__nombre", "plan__clave", "semestre", "clave"
    )


def por_revisar() -> list[dict]:
    """Las que se llaman igual en otro plan en curso y nadie ha dicho si son la misma.

    ``propuestas`` son las que conviene marcar: ni la que ya se dijo que no es, ni
    ninguna de un plan que tiene dos con ese nombre. ``confirmadas``, las que ya están
    con otra.
    """
    ya = Counter(
        Materia.objects.exclude(equivalencia=None).values_list(
            "equivalencia", flat=True
        )
    )
    iguales: dict[str, list[Materia]] = {}
    for m in _materias().filter(plan__activo=True):
        iguales.setdefault(_como(m.nombre), []).append(m)
    propuestas = []
    for nombre, suyas in sorted(iguales.items()):
        de_plan = Counter(m.plan_id for m in suyas)
        juntas = suyas[0].equivalencia and len({m.equivalencia for m in suyas}) == 1
        if not nombre or len(de_plan) == 1 or juntas or all(m.revisada for m in suyas):
            continue
        propuestas.append(
            {
                "nombre": suyas[0].nombre,
                "materias": suyas,
                "propuestas": [
                    m.pk
                    for m in suyas
                    if m.equivalencia or (not m.revisada and de_plan[m.plan_id] == 1)
                ],
                "confirmadas": [m.pk for m in suyas if ya[m.equivalencia] > 1],
            }
        )
    return propuestas


def juntas() -> list[list[Materia]]:
    """Las que ya se dijo que son la misma, por conjunto."""
    conjuntos: dict[uuid.UUID, list[Materia]] = {}
    for m in _materias().exclude(equivalencia=None):
        conjuntos.setdefault(m.equivalencia, []).append(m)
    # La que se quedó sola, porque se borraron las otras, ya no equivale a ninguna.
    return sorted(
        (c for c in conjuntos.values() if len(c) > 1), key=lambda c: _como(c[0].nombre)
    )


@transaction.atomic
def revisar(materias: list[Materia], otras: list[Materia]) -> None:
    """Son la misma, con las que ya estaban juntas; las ``otras`` que se vieron, no.

    Sin ninguna, solo no se vuelve a preguntar: lo ya confirmado se queda igual.
    """
    conjuntos = {m.equivalencia for m in materias if m.equivalencia}
    vistas = [m.pk for m in otras]
    todas = list(
        Materia.objects.filter(
            Q(pk__in=[m.pk for m in materias]) | Q(equivalencia__in=conjuntos)
        )
        .exclude(pk__in=vistas)
        .select_related("plan__carrera")
        .order_by("pk")
        .select_for_update(of=("self",))
    )
    de_plan: dict[int, Materia] = {}
    for m in todas:
        otra = de_plan.setdefault(m.plan_id, m)
        if otra != m:
            msg = (
                f"{plan_en_texto(m.plan)} tiene dos: «{otra.nombre}» y «{m.nombre}». "
                "Solo puede ir una de cada plan."
            )
            raise serializers.ValidationError({"materias": msg})
    # Primero se sueltan: si no, chocaría la que sale con la que entra de su plan.
    suelta = Materia.objects.filter(pk__in=vistas)
    suelta.filter(equivalencia__in=conjuntos).update(equivalencia=None)
    suelta.update(revisada=True)
    Materia.objects.filter(pk__in=[m.pk for m in todas]).update(
        equivalencia=uuid.uuid4(), revisada=True
    )


def tambien(grupo: Grupo) -> dict[int, list[dict]]:
    """De cada materia, los otros grupos en que se podría llevar ese semestre.

    ``se_empalma`` dice si choca con lo demás del grupo; vacío, si aún no hay horario.
    """
    suyas = grupo.clases.select_related("materia").prefetch_related("horas")
    horas = {c.pk: {(h.dia, h.numero) for h in c.horas.all()} for c in suyas}
    otras = (
        Clase.objects.filter(
            Q(materia__in=suyas.values("materia"))
            | Q(materia__equivalencia__in=suyas.values("materia__equivalencia")),
            grupo__periodo=grupo.periodo,
        )
        .exclude(grupo=grupo)
        .select_related("grupo__plan__carrera", "materia", "docente")
        .prefetch_related("horas")
        .order_by(*(f"grupo__{c}" for c in Grupo._meta.ordering))
    )
    por_materia: dict = {}
    for o in otras:
        de = o.materia.equivalencia or o.materia_id
        a_que_horas = {(h.dia, h.numero) for h in o.horas.all()}
        por_materia.setdefault(de, []).append((o, a_que_horas))
    grupos = {}
    for c in suyas:
        demas = set().union(*(hs for pk, hs in horas.items() if pk != c.pk))
        grupos[c.materia_id] = [
            {
                "grupo": o.grupo_id,
                "texto": str(o.grupo),
                "docente": o.docente.nombre if o.docente else "",
                "se_empalma": bool(demas & otra) if demas and otra else None,
            }
            for o, otra in por_materia.get(c.materia.equivalencia or c.materia_id, [])
        ]
    return grupos


def plan_en_texto(plan) -> str:
    """Como se lee al elegir uno: «IMTC, plan A34»."""
    return f"{plan.carrera.siglas or plan.carrera.nombre}, plan {plan.clave}"
