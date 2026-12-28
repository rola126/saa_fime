"""La carta descriptiva y la planeación de clase de cada docente, hora por hora.

Llevan lo que pide el syllabus de PRODEP (Perfil Deseable 2026): datos generales,
objetivos, temas, metodología, evaluación con su ponderación y recursos, y todo eso otra
vez en cada clase. Hay una por docente y materia en el semestre, no por grupo, y las
equivalentes cuentan como la misma. Los datos generales no se escriben: ya se saben.
"""

from django.db import transaction
from django.db.models import Count, F, Q, QuerySet
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from constancias.empleados import MachoteInvalidoError, machote, recortar, tabla
from constancias.models import Empleado
from constancias.padron import _texto
from constancias.periodos import semestre_de

from . import horario
from .encuestas import _iguales
from .models import SEMANAS, Clase, HoraPlaneada, Materia, Planeacion, PlazoDePlaneacion

LARGO = 1000  # letras en cada celda de una hora
# (título de la columna, campo, ancho, formato de Excel)
COLUMNAS = (
    ("Semana", "semana", 10, "0"),
    ("Hora", "numero", 8, "0"),
    ("Tema y subtemas", "tema", 38, "@"),
    ("Objetivo", "objetivo", 38, "@"),
    ("Metodología", "metodologia", 38, "@"),
    ("Evaluación", "evaluacion", 38, "@"),
    ("Recursos y bibliografía", "recursos", 38, "@"),
)
CAMPOS = tuple(campo for _, campo, *_ in COLUMNAS[2:])


def _las_que_da(**de) -> QuerySet[Clase]:
    """Las ya dichas por una persona o publicadas: las demás todavía pueden cambiar."""
    return (
        Clase.objects.filter(
            Q(docente_automatico=False) | Q(grupo__periodo__in=horario.publicados()),
            docente__isnull=False,
            **de,
        )
        .select_related("docente", "materia", "grupo__plan__carrera")
        .order_by(*Clase._meta.ordering, "grupo")
    )


def periodos(docente: Empleado) -> list[str]:
    """En los que da algo o ya planeó algo, del más nuevo al más viejo."""
    da = _las_que_da(docente=docente).values_list("grupo__periodo", flat=True)
    planeo = Planeacion.objects.filter(docente=docente)
    return sorted({*da, *planeo.values_list("periodo", flat=True)}, reverse=True)


def de_entrada(docente: Empleado, suyos: list[str]) -> str:
    """El primero, de este semestre en adelante, en que le falta algo."""
    vienen = sorted(p for p in suyos if p >= semestre_de(timezone.localdate()))
    for periodo in vienen:
        if any(d["faltan"] for d in de_cada_quien(periodo, docente=docente)):
            return periodo
    return next(iter(vienen or suyos), "")


def semanas_de(periodo: str) -> int:
    """Las que se dijeron al pedirlas."""
    plazo = PlazoDePlaneacion.objects.filter(periodo=periodo).first()
    return plazo.semanas if plazo else SEMANAS


def _con_hechas(planeaciones: QuerySet, semanas: int) -> QuerySet:
    """Cuántas horas ya tienen todo lo que se pide."""
    vacia = Q()
    for campo in CAMPOS:
        vacia |= Q(**{f"horas__{campo}": ""})
    total = semanas * (F("materia__horas_teoria") + F("materia__horas_practica"))
    llenas = ~vacia & Q(horas__numero__lte=total)
    return planeaciones.annotate(hechas=Count("horas", filter=llenas))


def carta_completa(p: Planeacion) -> bool:
    """Tiene objetivo, metodología, recursos y una evaluación que suma 100."""
    suma = sum(c["porciento"] for c in p.evaluacion)
    return bool(p.objetivo and p.metodologia and p.recursos and suma == 100)  # noqa: PLR2004


def de_cada_quien(periodo: str, **docente) -> list[dict]:
    """Por docente, sus materias y cómo va la planeación de cada una."""
    plazo = PlazoDePlaneacion.objects.filter(periodo=periodo).first()
    semanas = plazo.semanas if plazo else SEMANAS
    suyas: dict[Empleado, dict] = {}
    for c in _las_que_da(grupo__periodo=periodo, **docente):
        de_quien = suyas.setdefault(c.docente, {})
        m = c.materia
        una = de_quien.setdefault(m.equivalencia or m.pk, _materia(m, semanas))
        una["grupos"].append(str(c.grupo))
    planeadas = Planeacion.objects.filter(periodo=periodo, **docente)
    for p in _con_hechas(planeadas, semanas).select_related("docente", "materia"):
        de_quien = suyas.setdefault(p.docente, {})
        clave = p.materia.equivalencia or p.materia_id
        grupos = de_quien.get(clave, {"grupos": []})["grupos"]
        de_quien[clave] = _materia(p.materia, semanas, p) | {"grupos": grupos}
    return [
        _uno(quien, list(materias.values()), plazo)
        for quien, materias in sorted(suyas.items(), key=lambda par: par[0].nombre)
    ]


def _materia(m: Materia, semanas: int, p: Planeacion | None = None) -> dict:
    total = m.horas * semanas
    carta, hechas = bool(p and carta_completa(p)), p.hechas if p else 0
    return {
        "materia": m.pk,
        "nombre": m.nombre,
        "grupos": [],  # vacío: ya no la da, pero ahí queda lo que planeó
        "planeacion": p and p.pk,
        "carta": carta,
        "hechas": hechas,
        "total": total,
        "completa": carta and hechas >= total,
    }


def _uno(
    quien: Empleado, materias: list[dict], plazo: PlazoDePlaneacion | None
) -> dict:
    faltan = sum(bool(m["grupos"]) and not m["completa"] for m in materias)
    return {
        "id": quien.pk,
        "nombre": quien.nombre,
        "faltan": faltan if plazo else 0,
        "atrasada": bool(plazo and faltan and plazo.hasta < timezone.localdate()),
        "materias": sorted(materias, key=lambda m: m["nombre"]),
    }


@transaction.atomic
def empezar(docente: Empleado, periodo: str, materia: Materia) -> Planeacion:
    """La de esa materia o una equivalente; si no hay, una en blanco."""
    Empleado.objects.select_for_update().get(pk=docente.pk)  # que no nazcan dos
    de = {"materia__in": _iguales(materia)}
    ya = Planeacion.objects.filter(docente=docente, periodo=periodo, **de).first()
    if ya:
        return ya
    if not _las_que_da(docente=docente, grupo__periodo=periodo, **de).exists():
        raise ValidationError(
            {"non_field_errors": ["No das esa materia ese semestre."]}
        )
    return Planeacion.objects.create(docente=docente, periodo=periodo, materia=materia)


def programas(p: Planeacion) -> list[str]:
    """Las carreras de los grupos a los que se la da."""
    suyas = _las_que_da(
        docente=p.docente,
        grupo__periodo=p.periodo,
        materia__in=_iguales(p.materia),
    )
    nombres = {c.grupo.plan.carrera.nombre for c in suyas}
    return sorted(nombres) or [p.materia.plan.carrera.nombre]


def excel(p: Planeacion) -> bytes:
    """Un renglón por hora, con lo que ya se escribió."""
    hechas = {h.numero: h for h in p.horas.all()}
    a_la_semana = p.materia.horas
    filas = [
        [
            (n - 1) // a_la_semana + 1,
            n,
            *(getattr(hechas[n], c) if n in hechas else "" for c in CAMPOS),
        ]
        for n in range(1, a_la_semana * semanas_de(p.periodo) + 1)
    ]
    return machote("Planeación", COLUMNAS, filas)


def cargar(p: Planeacion, contenido: bytes) -> int:
    """Las horas que traen algo escrito; las vacías se quedan como estaban."""
    filas, titulos, columnas = tabla(contenido, COLUMNAS, {"semana"})
    total = p.materia.horas * semanas_de(p.periodo)
    leidas, errores = {}, []
    for fila_n, fila in enumerate(filas[titulos + 1 :], start=titulos + 2):
        crudo = {
            c: _texto(fila[i]) if i < len(fila) else "" for c, i in columnas.items()
        }
        textos = {campo: crudo[campo] for campo in CAMPOS}
        if not any(textos.values()):
            continue
        numero = int(crudo["numero"][:4]) if crudo["numero"].isdecimal() else 0
        mal = []
        if not 1 <= numero <= total:
            mal.append(f"la hora va de 1 a {total}")
        elif numero in leidas:
            mal.append(f"la hora {numero} está repetida")
        if any(len(t) > LARGO for t in textos.values()):
            mal.append(f"cada celda lleva hasta {LARGO} letras")
        if mal:
            errores.append(f"Fila {fila_n}: {'; '.join(mal)}.")
        leidas[numero] = HoraPlaneada(planeacion=p, numero=numero, **textos)
    if errores:
        raise MachoteInvalidoError(recortar(errores))
    if not leidas:
        raise MachoteInvalidoError(["El archivo no trae ninguna hora escrita."])
    HoraPlaneada.objects.bulk_create(
        leidas.values(),
        update_conflicts=True,
        unique_fields=["planeacion", "numero"],
        update_fields=CAMPOS,
    )
    return len(leidas)
