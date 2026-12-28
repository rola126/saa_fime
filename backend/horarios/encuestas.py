"""La encuesta de las materias que se abren aparte, con costo.

Las intrasemestrales son las que no se abrieron en el semestre; las intersemestrales van
al terminar, hoy solo en verano. El alumno dice cuáles llevaría de su plan y el
personal, cuáles es seguro que se abren. Contestar no inscribe ni cobra nada.
"""

from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from acceso.modulos import encendidos
from constancias.models import Alumno, PlanEstudios
from constancias.periodos import semestre_de

from .equivalentes import _como, plan_en_texto
from .models import Clase, Encuesta, Materia, Respuesta


def _las_que_van(encuesta: Encuesta) -> QuerySet[Materia]:
    """Intersemestrales, todas; intrasemestrales, las que no lleva ningún grupo."""
    materias = Materia.objects.all()
    if encuesta.tipo == Encuesta.Tipo.INTERSEMESTRAL:
        return materias
    abiertas = Clase.objects.filter(grupo__periodo=encuesta.periodo).order_by()
    iguales = abiertas.exclude(materia__equivalencia=None)
    ya_hay = Q(pk__in=abiertas.values("materia")) | Q(
        equivalencia__in=iguales.values("materia__equivalencia")
    )
    # Si ya se dijo que se abre, no desaparece al hacerle su grupo.
    return materias.filter(~ya_hay | Q(pk__in=encuesta.se_abren.values("pk")))


def _de_activos(encuesta: Encuesta) -> QuerySet[Respuesta]:
    return encuesta.respuestas.filter(alumno__estado=Alumno.Estado.ACTIVO)


def _iguales(materia: Materia) -> QuerySet[Materia]:
    """La materia y sus equivalentes."""
    if materia.equivalencia is None:
        return Materia.objects.filter(pk=materia.pk)
    return Materia.objects.filter(equivalencia=materia.equivalencia)


def resultados(encuesta: Encuesta) -> list[dict]:
    """Cada materia, con cuántos la llevarían; las equivalentes cuentan como una."""
    cuantos = dict(
        _de_activos(encuesta).order_by().values_list("materia").annotate(Count("pk"))
    )
    se_abren = set(encuesta.se_abren.values_list("pk", flat=True))
    juntas: dict = {}
    for m in _las_que_van(encuesta).select_related("plan__carrera"):
        juntas.setdefault(m.equivalencia or m.pk, []).append(m)
    filas = [
        {
            "id": suyas[0].pk,
            "nombre": suyas[0].nombre,
            "planes": [
                f"{plan_en_texto(m.plan)}, {m.semestre}.º semestre" for m in suyas
            ],
            "alumnos": sum(cuantos.get(m.pk, 0) for m in suyas),
            "se_abre": any(m.pk in se_abren for m in suyas),
        }
        for suyas in juntas.values()
    ]
    return sorted(filas, key=lambda f: (-f["alumnos"], _como(f["nombre"])))


def contestaron(encuesta: Encuesta) -> int:
    """Cuántos alumnos eligieron alguna."""
    return _de_activos(encuesta).values("alumno").distinct().count()


def quienes(encuesta: Encuesta, materia: Materia) -> list[dict]:
    """Los que la llevarían, de todas las carreras."""
    alumnos = Alumno.objects.filter(
        pk__in=_de_activos(encuesta)
        .filter(materia__in=_iguales(materia))
        .values("alumno")
    )
    return list(
        alumnos.order_by("nombre").values("matricula", "nombre", "carrera", "semestre")
    )


def decir_si_se_abre(encuesta: Encuesta, materia: Materia, *, si: bool) -> None:
    """Con sus equivalentes: así lo ven los alumnos de todas esas carreras."""
    if si:
        encuesta.se_abren.add(*_iguales(materia))
    else:
        encuesta.se_abren.remove(*_iguales(materia))


def _suyas(encuesta: Encuesta, alumno: Alumno) -> QuerySet[Materia]:
    """Las de su plan; ninguna si el padrón no dice cuál es."""
    plan = PlanEstudios.objects.filter(
        carrera__nombre=alumno.carrera, clave=alumno.plan
    )
    return _las_que_van(encuesta).filter(plan__in=plan)


def para(alumno: Alumno) -> list[dict]:
    """Lo que ve en su página, mientras dura el semestre.

    shortcut: las de invierno dejan de salir el 31 de diciembre; alargarlo si se
    autorizan y siguen en enero.
    """
    if "horarios" not in encendidos() or alumno.estado != Alumno.Estado.ACTIVO:
        return []
    hoy = timezone.localdate()
    suyas = []
    vigentes = Encuesta.objects.filter(periodo__gte=semestre_de(hoy))
    for e in vigentes.select_related("concepto").order_by("periodo", "tipo"):
        abierta = e.hasta >= hoy
        se_abren = set(e.se_abren.values_list("pk", flat=True))
        materias = [
            {
                "id": m.pk,
                "nombre": m.nombre,
                "semestre": m.semestre,
                "optativa": m.optativa,
                "se_abre": m.pk in se_abren,
            }
            for m in _suyas(e, alumno)
            if abierta or m.pk in se_abren
        ]
        if not abierta and not materias:
            continue
        marcadas = e.respuestas.filter(alumno=alumno, materia__in=_suyas(e, alumno))
        suyas.append(
            {
                "id": e.pk,
                "titulo": str(e),
                "hasta": e.hasta,
                "abierta": abierta,
                "precio": e.concepto.precio
                if e.concepto and e.concepto.activo
                else None,
                "materias": materias,
                "marcadas": list(marcadas.values_list("materia", flat=True)),
            }
        )
    return suyas


@transaction.atomic
def contestar(alumno: Alumno, encuesta: int, materias: list[int]) -> None:
    """Deja solo las que marcó ahora; puede cambiarlas mientras siga abierta."""
    hoy = timezone.localdate()
    if "horarios" not in encendidos() or alumno.estado != Alumno.Estado.ACTIVO:
        raise Http404
    vigentes = Encuesta.objects.filter(periodo__gte=semestre_de(hoy))
    esta = get_object_or_404(vigentes, pk=encuesta)
    if esta.hasta < hoy:
        raise ValidationError({"detail": "Esta encuesta ya se cerró."})
    elegidas = set(materias)
    if _suyas(esta, alumno).filter(pk__in=elegidas).count() != len(elegidas):
        msg = "Una de esas materias ya no se puede elegir. Vuelve a cargar la página."
        raise ValidationError({"detail": msg})
    esta.respuestas.filter(alumno=alumno).exclude(materia__in=elegidas).delete()
    Respuesta.objects.bulk_create(
        [Respuesta(encuesta=esta, alumno=alumno, materia_id=m) for m in elegidas],
        ignore_conflicts=True,
    )
