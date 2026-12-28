"""Cuántos alumnos se esperan en cada semestre de un plan.

Sale del padrón: los activos que hoy van en un semestre estarán en el que sigue. El
padrón no trae la carrera, así que solo cuenta a quienes ya la tienen anotada; donde no
hay ninguno se toman los de los grupos del semestre pasado.
"""

from django.db.models import Count, Sum
from django.utils import timezone

from constancias.models import Alumno, PlanEstudios
from constancias.periodos import anterior, semestre_de

from .models import Grupo


def esperados(plan: PlanEstudios, periodo: str) -> dict:
    """``{semestre: alumnos}`` y cuántos activos no tienen carrera anotada."""
    este, pasos, p = semestre_de(timezone.localdate()), 0, periodo
    while p > este:
        p, pasos = anterior(p), pasos + 1
    activos = Alumno.objects.filter(estado=Alumno.Estado.ACTIVO)
    hoy = dict(
        activos.filter(
            carrera=plan.carrera.nombre, plan=plan.clave, semestre__isnull=False
        )
        .order_by()
        .values_list("semestre")
        .annotate(Count("pk"))
    )
    antes = dict(
        Grupo.objects.filter(
            plan=plan,
            periodo=anterior(periodo),
            alumnos__isnull=False,
            encuesta=None,
        )
        .order_by()
        .values_list("semestre")
        .annotate(Sum("alumnos"))
    )
    semestres = {}
    for s in range(1, plan.duracion_semestres + 1):
        if cuantos := hoy.get(s - pasos) or antes.get(s - 1):
            semestres[s] = cuantos
    return {
        "semestres": semestres,
        "sin_carrera": activos.filter(carrera="").count(),
    }
