"""La encuesta de las materias que se abren aparte, con costo.

Las intrasemestrales son las que no se abrieron en el semestre; las intersemestrales van
al terminar, hoy solo en verano. El alumno dice cuáles llevaría de su plan y el
personal, cuáles es seguro que se abren; a esas el alumno se apunta. Contestar no cobra
nada; apuntarse le deja un adeudo, que paga como los demás, y su lugar es seguro cuando
se valida su pago.

La que se abre tiene su grupo: su docente, su salón y sus horas se ponen donde los de
todos, y así tampoco chocan con nada.
"""

from collections import Counter

from django.db import transaction
from django.db.models import Count, Prefetch, Q, QuerySet
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from acceso.modulos import encendidos
from constancias.models import Alumno, PlanEstudios
from constancias.periodos import semestre_de
from pagos import adeudos

from . import horario
from .equivalentes import _como, plan_en_texto
from .models import Clase, Encuesta, Grupo, Hora, Materia, Respuesta

ORDEN = ("pagada", "en_revision", "en_ficha", "por_pagar", "")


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


def _con_su_pago(respuestas: QuerySet[Respuesta]) -> QuerySet[Respuesta]:
    """Para preguntar ``situacion`` sin ir a la base por cada una."""
    return respuestas.select_related("adeudo__concepto").prefetch_related(
        "adeudo__renglones__ficha__pagos"
    )


def _iguales(materia: Materia) -> QuerySet[Materia]:
    """La materia y sus equivalentes."""
    if materia.equivalencia is None:
        return Materia.objects.filter(pk=materia.pk)
    return Materia.objects.filter(equivalencia=materia.equivalencia)


def _cursos(encuesta: Encuesta, horas: QuerySet[Hora]) -> dict:
    """Por materia o equivalencia, su grupo: quién la da y, de esas horas, cuáles."""
    clases = Clase.objects.filter(grupo__encuesta=encuesta).select_related(
        "grupo", "materia", "docente"
    )
    suyas = Prefetch("horas", horas.select_related("salon"), to_attr="puestas")
    return {
        c.materia.equivalencia or c.materia_id: c
        for c in clases.prefetch_related(suyas)
    }


def resultados(encuesta: Encuesta) -> list[dict]:
    """Cada materia, con cuántos la llevarían; las equivalentes cuentan como una."""
    cuantos = dict(
        _de_activos(encuesta).order_by().values_list("materia").annotate(Count("pk"))
    )
    apuntados, pagados = Counter(), Counter()
    for r in _con_su_pago(_de_activos(encuesta).exclude(adeudo=None)):
        apuntados[r.materia_id] += r.situacion != ""
        pagados[r.materia_id] += r.situacion == "pagada"
    se_abren = set(encuesta.se_abren.values_list("pk", flat=True))
    cursos = _cursos(encuesta, Hora.objects.all())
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
            "apuntados": sum(apuntados[m.pk] for m in suyas),
            "pagados": sum(pagados[m.pk] for m in suyas),
            "se_abre": any(m.pk in se_abren for m in suyas),
            "grupo": {
                "id": c.grupo_id,
                "periodo": c.grupo.periodo,
                "docente": c.docente.nombre if c.docente else "",
                "horario": horario.en_texto(c.puestas),
            }
            if (c := cursos.get(de))
            else None,
        }
        for de, suyas in juntas.items()
    ]
    return sorted(filas, key=lambda f: (-f["alumnos"], _como(f["nombre"])))


def contestaron(encuesta: Encuesta) -> int:
    """Cuántos alumnos eligieron alguna."""
    return _de_activos(encuesta).values("alumno").distinct().count()


def quienes(encuesta: Encuesta, materia: Materia) -> list[dict]:
    """Los que la llevarían, de todas las carreras; primero los que ya la pagaron."""
    suyas = _de_activos(encuesta).filter(materia__in=_iguales(materia))
    suyas = _con_su_pago(suyas.select_related("alumno")).order_by("alumno__nombre")
    alumnos = [
        {
            "matricula": r.alumno.matricula,
            "nombre": r.alumno.nombre,
            "carrera": r.alumno.carrera,
            "semestre": r.alumno.semestre,
            "situacion": r.situacion,
        }
        for r in suyas
    ]
    return sorted(alumnos, key=lambda a: ORDEN.index(a["situacion"]))


def _apuntados(encuesta: Encuesta, materia: Materia) -> list[Respuesta]:
    """Los que ya la deben o la pagaron; nadie más se apunta ni hace ficha mientras."""
    Encuesta.objects.select_for_update().get(pk=encuesta.pk)
    suyas = encuesta.respuestas.filter(materia__in=_iguales(materia))
    suyas = suyas.exclude(adeudo=None).filter(adeudo__cancelado=None)
    alumnos = Alumno.objects.filter(pk__in=suyas.values("alumno")).order_by("pk")
    list(alumnos.select_for_update().values_list("pk"))
    return list(_con_su_pago(suyas))


def _sin_ficha(respuesta: Respuesta) -> bool:
    """No ha pagado nada ni trae una ficha con la que podría estar pagando."""
    return respuesta.situacion == "por_pagar" and not respuesta.adeudo.abonos


@transaction.atomic
def decir_si_se_abre(encuesta: Encuesta, materia: Materia, usuario, *, si: bool):
    """Con sus equivalentes: así lo ven los alumnos de todas esas carreras.

    Con eso nace su grupo. Si ya no se abre, se quita con su docente y sus horas, y a
    quien se apuntó y no ha pagado se le quita el cobro.
    """
    apuntados = _apuntados(encuesta, materia)
    clases = Clase.objects.filter(
        grupo__encuesta=encuesta, materia__in=_iguales(materia)
    )
    if si:
        encuesta.se_abren.add(*_iguales(materia))
        if not clases.exists():
            _hacer_grupo(encuesta, materia)
        return
    if con_ficha := sum(not _sin_ficha(r) for r in apuntados):
        msg = (
            f"Todavía no se puede. Alumnos que ya hicieron su ficha o pagaron: "
            f"{con_ficha}. La ficha que no se paga se vence sola; a quien ya pagó, "
            "primero se le anula su pago en Pagos, para devolvérselo."
        )
        raise ValidationError({"detail": msg})
    for r in apuntados:
        adeudos.cancelar(r.adeudo, usuario, "No se abrió la materia")
    encuesta.se_abren.remove(*_iguales(materia))
    grupos = list(clases.values_list("grupo", flat=True))
    Hora.objects.filter(clase__in=clases).delete()
    clases.delete()
    Grupo.objects.filter(pk__in=grupos).delete()


def _hacer_grupo(encuesta: Encuesta, materia: Materia) -> None:
    """Uno solo, del plan de esa materia, para los de todas las equivalentes."""
    entre = encuesta.tipo == Encuesta.Tipo.INTERSEMESTRAL
    interesados = _de_activos(encuesta).filter(materia__in=_iguales(materia))
    grupo = Grupo.objects.create(
        periodo=encuesta.van_en,
        plan=materia.plan,
        semestre=materia.semestre,
        nombre=f"{'Inter' if entre else 'Intra'} {materia.clave}",
        encuesta=encuesta,
        alumnos=interesados.count() or None,
    )
    Clase.objects.create(grupo=grupo, materia=materia)


@transaction.atomic
def quitar_sin_pagar(encuesta: Encuesta, materia: Materia, usuario) -> None:
    """A quien se apuntó y no pagó: que no quede debiendo lo que no va a llevar."""
    for r in _apuntados(encuesta, materia):
        if _sin_ficha(r):
            adeudos.cancelar(r.adeudo, usuario, "No pagó a tiempo la materia")


def _suyas(encuesta: Encuesta, alumno: Alumno) -> QuerySet[Materia]:
    """Las de su plan; ninguna si el padrón no dice cuál es."""
    plan = PlanEstudios.objects.filter(
        carrera__nombre=alumno.carrera, clave=alumno.plan
    )
    return _las_que_van(encuesta).filter(plan__in=plan)


def _puede_apuntarse(encuesta: Encuesta) -> bool:
    """Ya se sabe cuánto cuesta y no se ha pasado el día."""
    concepto, hasta = encuesta.concepto, encuesta.apuntarse_hasta
    con_precio = "pagos" in encendidos() and concepto and concepto.activo
    return bool(con_precio) and (hasta is None or hasta >= timezone.localdate())


def _como_va(curso: Clase | None) -> dict:
    """Lo que ya se le puede decir al alumno de quién la da y cuándo."""
    horas = curso.puestas if curso else []
    # Al que puso el sistema se le ve con sus horas, cuando se publican.
    ya = curso and curso.docente and (horas or not curso.docente_automatico)
    return {
        "docente": curso.docente.nombre if ya else "",
        "horario": horario.en_texto(horas),
    }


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
    for e in vigentes.select_related("concepto").order_by("periodo", "-tipo"):
        abierta = e.hasta >= hoy
        se_abren = set(e.se_abren.values_list("pk", flat=True))
        respuestas = {
            r.materia_id: r for r in _con_su_pago(e.respuestas.filter(alumno=alumno))
        }
        cursos = _cursos(e, Hora.objects.filter(horario.a_la_vista()))
        materias = [
            {
                "id": m.pk,
                "nombre": m.nombre,
                "semestre": m.semestre,
                "optativa": m.optativa,
                "se_abre": m.pk in se_abren,
                "marcada": m.pk in respuestas,
                "situacion": respuestas[m.pk].situacion if m.pk in respuestas else "",
                **_como_va(cursos.get(m.equivalencia or m.pk)),
            }
            for m in _suyas(e, alumno)
            if abierta or m.pk in se_abren
        ]
        if not abierta and not materias:
            continue
        suyas.append(
            {
                "id": e.pk,
                "titulo": str(e),
                "hasta": e.hasta,
                "abierta": abierta,
                "precio": e.concepto.precio
                if e.concepto and e.concepto.activo
                else None,
                "puede_apuntarse": _puede_apuntarse(e),
                "apuntarse_hasta": e.apuntarse_hasta,
                "empiezan": e.empiezan,
                "materias": materias,
            }
        )
    return suyas


def _vigente(alumno: Alumno, encuesta: int) -> Encuesta:
    """La que le toca a ese alumno; mientras se usa, nadie más la cambia."""
    if "horarios" not in encendidos() or alumno.estado != Alumno.Estado.ACTIVO:
        raise Http404
    vigentes = Encuesta.objects.filter(
        periodo__gte=semestre_de(timezone.localdate())
    ).select_for_update(of=("self",))
    return get_object_or_404(vigentes.select_related("concepto"), pk=encuesta)


@transaction.atomic
def contestar(alumno: Alumno, encuesta: int, materias: list[int]) -> None:
    """Deja solo las que marcó ahora; a la que ya se apuntó no se le mueve."""
    esta = _vigente(alumno, encuesta)
    if esta.hasta < timezone.localdate():
        raise ValidationError({"detail": "Esta encuesta ya se cerró."})
    elegidas = set(materias)
    if _suyas(esta, alumno).filter(pk__in=elegidas).count() != len(elegidas):
        msg = "Una de esas materias ya no se puede elegir. Vuelve a cargar la página."
        raise ValidationError({"detail": msg})
    otras = esta.respuestas.filter(alumno=alumno).exclude(materia__in=elegidas)
    quitar = [r.pk for r in _con_su_pago(otras) if not r.situacion]
    Respuesta.objects.filter(pk__in=quitar).delete()
    Respuesta.objects.bulk_create(
        [Respuesta(encuesta=esta, alumno=alumno, materia_id=m) for m in elegidas],
        ignore_conflicts=True,
    )


@transaction.atomic
def apuntarse(alumno: Alumno, encuesta: int, materia: int) -> None:
    """A una que ya es seguro que se abre: le queda por pagar, al precio de hoy."""
    esta = _vigente(alumno, encuesta)
    if not _puede_apuntarse(esta):
        msg = "Ahora no te puedes apuntar. Pregunta en la ventanilla de tu secretaria."
        raise ValidationError({"detail": msg})
    suya = _suyas(esta, alumno).filter(pk=materia, pk__in=esta.se_abren.values("pk"))
    if (suya := suya.first()) is None:
        msg = "Esa materia no se va a abrir. Vuelve a cargar la página."
        raise ValidationError({"detail": msg})
    adeudos.exigir_cuotas(alumno)
    respuesta, _ = esta.respuestas.get_or_create(alumno=alumno, materia=suya)
    if respuesta.situacion:  # tocó dos veces
        return
    respuesta.adeudo = adeudos.cargar(
        None,
        alumno=alumno,
        concepto=esta.concepto,
        semestre=esta.periodo,
        # Con su clave: en un plan puede haber dos que se llaman igual.
        detalle=str(suya)[:100],
        monto=esta.concepto.precio,
    )
    respuesta.save(update_fields=["adeudo"])


@transaction.atomic
def ya_no_va(alumno: Alumno, encuesta: int, materia: int) -> None:
    """Se arrepintió antes de hacer su ficha: ya no la debe."""
    Alumno.objects.select_for_update().get(pk=alumno.pk)  # ni haciendo su ficha
    suya = get_object_or_404(
        Respuesta, alumno=alumno, encuesta=encuesta, materia=materia
    )
    if not _sin_ficha(suya):
        msg = (
            "Ya tienes una ficha para pagarla: si no la pagas, se vence y entonces te "
            "puedes quitar. Si ya la pagaste, acude con tu secretaria."
        )
        raise ValidationError({"detail": msg})
    adeudos.cancelar(suya.adeudo, None, "Ya no la va a llevar")
    suya.delete()
