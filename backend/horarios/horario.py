"""El horario a mano, sin que choquen el grupo, el docente ni el salón.

Dos grupos pueden tomar juntos una clase: la misma materia o una equivalente, a la misma
hora, en el mismo salón y con el mismo docente. Todo lo demás que coincida es un choque.
"""

from collections import Counter
from datetime import date

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.text import capfirst
from rest_framework import serializers

from constancias.models import Empleado
from constancias.periodos import semestre_de

from .models import (
    Armado,
    Clase,
    Docencia,
    Grupo,
    Hora,
    Materia,
    MateriaDeDocente,
    Salon,
    rango,
    tramo,
)


def _de_uno_en_uno(clase: Clase) -> None:
    """Dos personas no ponen a la vez dos clases que chocan."""
    grupos = Grupo.objects.filter(periodo=clase.grupo.periodo).order_by("pk")
    list(grupos.select_for_update().values_list("pk"))
    clase.refresh_from_db(fields=["docente"])  # pudo cambiar mientras se esperaba


def _juntos(hora: Hora, clase: Clase, salon: Salon | None) -> bool:
    """¿Sería la misma clase? A quien le falta docente todavía no choca por eso."""
    suya, otra = clase.materia, hora.clase.materia
    misma = suya == otra or (
        suya.equivalencia and suya.equivalencia == otra.equivalencia
    )
    docentes = {clase.docente_id, hora.clase.docente_id} - {None}
    return bool(misma and salon and hora.salon_id == salon.pk and len(docentes) < 2)


def ocupadas(clase: Clase, salon: Salon | None) -> dict[tuple, tuple[bool, str]]:
    """Por día y hora, lo que ya hay a esa hora: si aun así cabe la clase, y qué es."""
    de = Q(clase__grupo=clase.grupo_id)
    if clase.docente_id:
        de |= Q(clase__docente=clase.docente_id)
    if salon:
        de |= Q(salon=salon)
    hay: dict[tuple, tuple[bool, str]] = {}
    for h in (
        Hora.objects.filter(de, clase__grupo__periodo=clase.grupo.periodo)
        .exclude(clase=clase)
        .select_related(
            "clase__grupo__plan__carrera", "clase__materia", "clase__docente", "salon"
        )
    ):
        cabe = False
        if h.clase.grupo_id == clase.grupo_id:
            que = f"El grupo tiene {h.clase.materia.nombre}"
        elif _juntos(h, clase, salon):
            cabe, que = True, f"Junto con {h.clase.grupo}"
        elif salon and h.salon_id == salon.pk:
            que = f"{salon.nombre} lo tiene {h.clase.grupo}"
        else:
            que = f"{h.clase.docente.nombre} está con {h.clase.grupo}"
        if not cabe or (h.dia, h.numero) not in hay:  # lo que choca se dice primero
            hay[h.dia, h.numero] = cabe, que
    suya = Docencia.objects.filter(empleado=clase.docente_id).select_related("empleado")
    for docencia in suya:
        for hora in docencia.no_puede:
            if hay.get(divmod(hora, 100), (True, ""))[0]:
                que = f"{docencia.empleado.nombre} no puede"
                hay[divmod(hora, 100)] = False, que
    return hay


def _no_choca(clase: Clase, salon: Salon | None, dia: int, numero: int) -> None:
    cabe, que = ocupadas(clase, salon).get((dia, numero), (True, ""))
    if not cabe:
        cuando = f"el {Hora.Dia(dia).label.lower()} de {tramo(numero)}"
        raise serializers.ValidationError({"non_field_errors": [f"{que} {cuando}."]})


@transaction.atomic
def poner(clase: Clase, salon: Salon | None, dia: int, numero: int) -> None:
    """Pone una hora de la clase; si ya estaba ahí, la pasa a ese salón."""
    _de_uno_en_uno(clase)
    otras = clase.horas.exclude(dia=dia, numero=numero).count()
    # En vacaciones son pocas semanas: se dan más horas en cada una.
    entre = clase.grupo.periodo.endswith("V")
    if not entre and otras >= clase.materia.horas:
        msg = f"{clase.materia.nombre} ya tiene sus {clase.materia.horas} horas."
        raise serializers.ValidationError({"non_field_errors": [msg]})
    _no_choca(clase, salon, dia, numero)
    clase.horas.update_or_create(
        dia=dia, numero=numero, defaults={"salon": salon, "automatica": False}
    )


@transaction.atomic
def asignar(clase: Clase, docente: Empleado | None) -> None:
    """Pone o quita a quien la da, si está libre a las horas que ya tiene la clase."""
    _de_uno_en_uno(clase)
    clase.docente, clase.docente_automatico = docente, False
    if docente:
        for h in clase.horas.select_related("salon"):
            _no_choca(clase, h.salon, h.dia, h.numero)
    clase.save(update_fields=["docente", "docente_automatico"])


def quitar_lo_automatico(periodo: str) -> None:
    """Quita lo que puso el sistema al armar; lo hecho a mano se queda."""
    Hora.objects.filter(clase__grupo__periodo=periodo, automatica=True).delete()
    Clase.objects.filter(grupo__periodo=periodo, docente_automatico=True).update(
        docente=None, docente_automatico=False
    )


def materias_que_da(empleado: Empleado) -> dict[Materia, tuple[int | None, list[str]]]:
    """Las anotadas y las que ya se le dieron en un grupo; las equivalentes, una vez.

    De cada una, de cuántas horas seguidas la quiere y en qué grupos la da.
    """
    suyas: dict = {}
    for m in MateriaDeDocente.objects.filter(
        docencia__empleado=empleado
    ).select_related("materia__plan__carrera"):
        de = m.materia.equivalencia or m.materia_id
        suyas.setdefault(de, (m.materia, m.de_a, []))
    for c in Clase.objects.filter(
        docente=empleado,
        docente_automatico=False,
        grupo__periodo__gte=semestre_de(timezone.localdate()),
    ).select_related("materia__plan__carrera", "grupo__plan__carrera"):
        de = c.materia.equivalencia or c.materia_id
        suyas.setdefault(de, (c.materia, None, []))[2].append(str(c.grupo))
    return {materia: (de_a, grupos) for materia, de_a, grupos in suyas.values()}


def repetidas(periodo: str) -> Counter:
    """Por docente, las horas que no se le cuentan dos veces: da juntos a dos grupos."""
    veces = Counter(
        Hora.objects.filter(clase__grupo__periodo=periodo)
        .exclude(clase__docente=None)
        .order_by()
        .values_list("clase__docente", "dia", "numero")
    )
    de_mas: Counter = Counter()
    for (docente, _dia, _numero), n in veces.items():
        de_mas[docente] += n - 1
    return de_mas


def periodo_de(fecha: date) -> str:
    """El de las clases que hay ese día; julio es de las intersemestrales."""
    if fecha.month == 7:  # noqa: PLR2004
        return f"{fecha.year}-1V"
    return semestre_de(fecha)


def docente_de(usuario) -> Empleado | None:
    """El de esa cuenta: su usuario es su número de expediente."""
    return Empleado.objects.filter(expediente__iexact=usuario.get_username()).first()


def publicados() -> QuerySet:
    """Los semestres cuyo horario ya se entregó."""
    return Armado.objects.filter(publicado__isnull=False).values("periodo")


def a_la_vista() -> Q:
    """Las horas que ya pueden ver docentes y alumnos: las publicadas.

    Las de una materia con costo, en cuanto una persona las pone: se abren cuando el
    horario del semestre ya se entregó, o en vacaciones.
    """
    return Q(clase__grupo__periodo__in=publicados()) | Q(
        clase__grupo__encuesta__isnull=False, automatica=False
    )


def con_horario() -> set[str]:
    """Los periodos con horas que ya se pueden ver."""
    horas = Hora.objects.filter(a_la_vista()).order_by()
    return set(horas.values_list("clase__grupo__periodo", flat=True).distinct())


def en_texto(horas) -> list[str]:
    """Lo seguido va junto: «Lunes y miércoles, 7:00 a 8:40, Aula 3»."""
    ratos: list[list] = []
    for h in sorted(horas, key=lambda h: (h.dia, h.numero)):
        if ratos and ratos[-1][:2] == [h.dia, h.salon] and ratos[-1][3] == h.numero - 1:
            ratos[-1][3] = h.numero
        else:
            ratos.append([h.dia, h.salon, h.numero, h.numero])
    dias: dict[tuple, list[str]] = {}
    for dia, *rato in ratos:
        dias.setdefault(tuple(rato), []).append(Hora.Dia(dia).label.lower())
    return [
        f"{capfirst(' y '.join(', '.join(suyos).rsplit(', ', 1)))}, "
        f"{rango(desde, hasta)}, {salon or 'falta decir el salón'}"
        for (salon, desde, hasta), suyos in dias.items()
    ]


def ver(periodo: str, *filtros: Q, **de) -> list[dict]:
    """Las horas de un grupo, un docente o un salón."""
    del_semestre = Hora.objects.filter(clase__grupo__periodo=periodo).select_related(
        "clase__grupo__plan__carrera", "clase__materia", "clase__docente", "salon"
    )
    horas = list(
        del_semestre.filter(*filtros, **de).order_by("dia", "numero", "clase__grupo")
    )
    en_salon: dict[tuple, list[Grupo]] = {}
    for h in del_semestre.filter(salon__in={h.salon_id for h in horas} - {None}):
        en_salon.setdefault((h.salon_id, h.dia, h.numero), []).append(h.clase.grupo)
    return [
        {
            "dia": h.dia,
            "numero": h.numero,
            "grupo": h.clase.grupo_id,
            "grupo_texto": str(h.clase.grupo),
            "materia": h.clase.materia_id,
            "materia_nombre": h.clase.materia.nombre,
            "docente": h.clase.docente_id,
            "docente_nombre": h.clase.docente.nombre if h.clase.docente else "",
            "salon": h.salon_id,
            "salon_nombre": h.salon.nombre if h.salon else "",
            "junto": [
                str(g)
                for g in en_salon.get((h.salon_id, h.dia, h.numero), [])
                if g != h.clase.grupo
            ],
        }
        for h in horas
    ]
