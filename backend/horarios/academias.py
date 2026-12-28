"""Las academias: sus reuniones, quién va, quién fue y qué se acordó.

Convoca quien la coordina o quien arma los horarios. Al pasar lista nace su minuta, la
misma de «Oficios y minutas», con su folio.
"""

from collections import defaultdict
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Prefetch, Q, QuerySet
from django.db.models.functions import Upper
from django.utils import timezone
from reportlab.lib.units import cm
from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, Spacer
from rest_framework import serializers

from constancias.models import Empleado, permisos_de
from constancias.pdf import AZUL, escape, fecha_larga, texto_de
from constancias.periodos import es_inhabil, semestre_de, siguiente
from oficios.models import Minuta
from oficios.services import cambiar_minuta, crear_minuta
from pagos.ficha import (
    DATO,
    ETIQUETA,
    TEXTO,
    TITULO,
    hoja_membretada,
    tabla_de_renglones,
)

from . import horario
from .models import ENTRADA, MINUTOS, Academia, Asistente, Hora, Reunion


def _no(mensaje: str) -> serializers.ValidationError:
    return serializers.ValidationError({"non_field_errors": [mensaje]})


def de_quien(usuario) -> QuerySet[Academia]:
    """Las que puede ver: las suyas o, con permiso, todas."""
    permisos = permisos_de(usuario)
    if permisos.ve_docentes or permisos.coordina_docentes:
        return Academia.objects.all()
    yo = horario.docente_de(usuario)
    return Academia.objects.filter(miembros=yo) if yo else Academia.objects.none()


def convoca(academia: Academia, usuario, yo: Empleado | None) -> bool:
    """La coordina, o coordina a los docentes."""
    suya = yo is not None and academia.coordina_id == yo.pk
    return suya or permisos_de(usuario).coordina_docentes


def periodos(suyas: QuerySet[Academia], *, arma: bool) -> tuple[list[str], str]:
    """Los semestres que se pueden ver, del más nuevo al más viejo, y con cuál empezar.

    Las dos últimas semanas de un semestre ya se empieza con el que sigue.
    """
    con = set(suyas.order_by().values_list("periodo", flat=True))
    este = semestre_de(timezone.localdate() + timedelta(days=15))
    todos = con | {este, siguiente(este)} if arma else con
    vigentes = [p for p in con if p >= este]
    entrada = min(vigentes) if vigentes else este if arma else max(con, default="")
    return sorted(todos, reverse=True), entrada


def por_traer(periodo: str) -> tuple[str, QuerySet[Academia]]:
    """El semestre anterior con academias, y las suyas que aquí todavía no están."""
    antes = Academia.objects.filter(periodo__lt=periodo)
    de = antes.order_by("-periodo").values_list("periodo", flat=True).first() or ""
    con_nombre = Academia.objects.annotate(igual=Upper("nombre"))
    ya = con_nombre.filter(periodo=periodo).values("igual")
    return de, con_nombre.filter(periodo=de).exclude(igual__in=ya)


@transaction.atomic
def traer(periodo: str) -> int:
    """Las del semestre anterior, con su gente, para cambiar solo a quien cambió."""
    de, _ = por_traer(periodo)
    # Si se pulsa dos veces, la segunda espera y ya no encuentra qué traer.
    list(Academia.objects.select_for_update().filter(periodo=de).order_by("pk"))
    suyas = list(por_traer(periodo)[1].prefetch_related("miembros"))
    for a in suyas:
        nueva = Academia.objects.create(
            periodo=periodo, nombre=a.nombre, coordina_id=a.coordina_id
        )
        nueva.miembros.set(a.miembros.all())
    return len(suyas)


def con_todo(
    academias: QuerySet[Academia], desde: date = date.min
) -> QuerySet[Academia]:
    """Con su gente y sus reuniones desde ese día, sin una consulta por cada una."""
    reuniones = Reunion.objects.filter(fecha__gte=desde).select_related("minuta")
    return academias.select_related("coordina").prefetch_related(
        "miembros",
        Prefetch(
            "reuniones", reuniones.prefetch_related("asistentes__docente"), "suyas"
        ),
    )


def en_datos(
    r: Reunion, academia: Academia, yo: Empleado | None, *, choca: bool = False
) -> dict:
    """Una reunión para la pantalla."""
    acta = r.acta
    dijeron = {a.docente: a for a in r.asistentes.all()}
    # Ya que se pasó lista, los que eran entonces; antes, los que son ahora.
    personas = list(dijeron) if acta else list(academia.miembros.all())
    mia = dijeron.get(yo)
    return {
        "id": r.pk,
        "academia": academia.nombre,
        "fecha": r.fecha,
        "desde": f"{r.desde:%H:%M}",
        "hasta": f"{r.hasta:%H:%M}",
        "lugar": r.lugar,
        "asunto": r.asunto,
        "cancelada": r.cancelada,
        "folio": acta.folio if acta else "",
        "acuerdos": acta.resumen if acta else "",
        "voy": mia.va if mia else None,
        "personas": [
            {
                "id": p.pk,
                "nombre": p.nombre,
                "va": dijeron[p].va if p in dijeron else None,
                "fue": bool(acta and dijeron[p].fue),
            }
            for p in sorted(personas, key=lambda p: p.nombre)
        ],
        "avisos": avisos(r, personas) if choca and not (acta or r.cancelada) else [],
    }


def avisos(r: Reunion, personas: list[Empleado]) -> list[str]:
    """Por qué convendría otro día u otra hora; no lo impide."""
    if es_inhabil(r.fecha):
        return ["Ese día es inhábil o de vacaciones."]
    horas = Hora.objects.filter(
        Q(automatica=False) | Q(clase__grupo__periodo__in=horario.publicados()),
        clase__docente__in=personas,
        clase__grupo__periodo=horario.periodo_de(r.fecha),
        dia=r.fecha.isoweekday(),
    ).select_related("clase__docente")
    desde, hasta = (h.hour * 60 + h.minute for h in (r.desde, r.hasta))
    ocupados = {
        h.clase.docente.nombre
        for h in horas
        if desde < ENTRADA + h.numero * MINUTOS
        and ENTRADA + (h.numero - 1) * MINUTOS < hasta
    }
    return [f"{nombre} da clase a esa hora." for nombre in sorted(ocupados)]


def _abierta(reunion: Reunion) -> Reunion:
    """La misma, sin que nadie más la cambie mientras; si ya se cerró, no."""
    reunion = Reunion.objects.select_for_update().get(pk=reunion.pk)
    if reunion.cancelada:
        msg = "Esa reunión está cancelada."
        raise _no(msg)
    if reunion.acta:
        msg = f"Ya tiene su minuta, {reunion.acta.folio}."
        raise _no(msg)
    return reunion


@transaction.atomic
def cambiar(reunion: Reunion, datos: dict) -> None:
    """Si cambia el día o la hora, se vuelve a preguntar quién va."""
    reunion = _abierta(reunion)
    antes = reunion.fecha, reunion.desde, reunion.hasta
    for campo, valor in datos.items():
        setattr(reunion, campo, valor)
    reunion.save()
    if antes != (reunion.fecha, reunion.desde, reunion.hasta):
        reunion.asistentes.all().delete()


@transaction.atomic
def cancelar(reunion: Reunion) -> None:
    """Se queda a la vista, para que se enteren."""
    reunion = _abierta(reunion)
    reunion.cancelada = True
    reunion.save(update_fields=["cancelada"])


@transaction.atomic
def contestar(reunion: Reunion, yo: Empleado, va: bool) -> None:  # noqa: FBT001
    """Dice si va; puede cambiar de opinión hasta ese día."""
    reunion = _abierta(reunion)
    if reunion.fecha < timezone.localdate():
        msg = "Esa reunión ya pasó."
        raise _no(msg)
    reunion.asistentes.update_or_create(docente=yo, defaults={"va": va})


@transaction.atomic
def pasar_lista(reunion: Reunion, fueron: list[int], acuerdos: str, usuario) -> None:
    """Anota quiénes fueron y hace la minuta; se corrige mientras no la aprueben."""
    reunion = Reunion.objects.select_for_update().get(pk=reunion.pk)
    acta = reunion.acta
    if reunion.cancelada:
        msg = "Esa reunión está cancelada."
        raise _no(msg)
    if reunion.fecha > timezone.localdate():
        msg = "Se pasa lista el día de la reunión o después."
        raise _no(msg)
    if acta and acta.estado != Minuta.Estado.BORRADOR:
        msg = f"La minuta {acta.folio} ya se aprobó."
        raise _no(msg)
    academia = reunion.academia
    eran = Empleado.objects.filter(pk__in=reunion.asistentes.values("docente"))
    personas = list((eran if acta else academia.miembros).order_by("nombre", "pk"))
    presentes = [p for p in personas if p.pk in fueron]
    if len(presentes) != len(set(fueron)):
        msg = "Alguien de la lista no es de esta academia."
        raise _no(msg)
    # Quien contestó y ya no es de la academia no cuenta.
    reunion.asistentes.exclude(docente__in=personas).delete()
    for p in personas:
        reunion.asistentes.update_or_create(docente=p, defaults={"fue": p in presentes})
    datos = {
        "titulo": f"Academia: {academia.nombre}",
        "tipo": Minuta.Tipo.ACADEMIA,
        "fecha": reunion.fecha,
        "hora_inicio": reunion.desde,
        "hora_fin": reunion.hasta,
        "lugar": reunion.lugar,
        "convoco": academia.coordina.nombre if academia.coordina else "",
        "asistentes": [{"empleado": p, "fue": p in presentes} for p in personas],
        "resumen": acuerdos,
    }
    if acta:
        cambiar_minuta(acta, datos)
    else:
        temas = [t.strip() for t in reunion.asunto.splitlines() if t.strip()]
        datos["puntos"] = [{"titulo": t} for t in temas]
        reunion.minuta = crear_minuta(datos, usuario)
        reunion.save(update_fields=["minuta"])


def por_venir(yo: Empleado) -> list[dict]:
    """Las de hoy en adelante, de todas sus academias."""
    suyas = con_todo(Academia.objects.filter(miembros=yo), timezone.localdate())
    reuniones = [en_datos(r, a, yo) for a in suyas for r in a.suyas]
    return sorted(reuniones, key=lambda r: (r["fecha"], r["desde"]))


def _con_lista(**de) -> QuerySet[Reunion]:
    """Las reuniones en que ya se pasó lista."""
    hechas = Reunion.objects.filter(minuta__isnull=False, **de)
    return hechas.exclude(minuta__estado=Minuta.Estado.CANCELADA)


def participaciones(docentes: list[Empleado]) -> list[tuple]:
    """Por docente y academia de un semestre a la que fue: de cuándo a cuándo."""
    fechas = defaultdict(list)
    for docente, pk, nombre, fecha in Asistente.objects.filter(
        docente__in=docentes, fue=True, reunion__in=_con_lista()
    ).values_list(
        "docente", "reunion__academia", "reunion__academia__nombre", "reunion__fecha"
    ):
        fechas[docente, pk, nombre].append(fecha)
    return [
        (docente, pk, nombre, min(suyas), max(suyas))
        for (docente, pk, nombre), suyas in fechas.items()
    ]


def constancia(docente: Empleado, academia: Academia) -> bytes:
    """A cuáles reuniones del semestre fue, con renglón para las firmas."""
    todas = _con_lista(academia=academia)
    suyas = todas.filter(asistentes__docente=docente, asistentes__fue=True)
    filas = [[Paragraph(t, ETIQUETA) for t in ("Fecha", "Minuta", "Asunto")]]
    for r in suyas.select_related("minuta"):
        asunto = escape(r.asunto).replace("\n", "<br/>")
        datos = (fecha_larga(r.fecha), r.minuta.folio, asunto)
        filas.append([Paragraph(t, TEXTO) for t in datos])
    firmas = [
        (academia.coordina.nombre if academia.coordina else "", "Coordina la academia"),
        ("", "Secretaría Académica"),
    ]
    contenido = [
        Paragraph("Participación en academia", TITULO),
        Paragraph(escape(docente.nombre), DATO),
        Paragraph(
            f"Asistió a {suyas.count()} de las {todas.count()} reuniones de la "
            f"academia de {escape(academia.nombre)}. "
            f"Semestre: {texto_de(academia.periodo)}.",
            TEXTO,
        ),
        Spacer(1, 0.4 * cm),
        tabla_de_renglones(filas, [4.5 * cm, 3.5 * cm, None]),
    ]
    for nombre, cargo in firmas:
        contenido.append(
            KeepTogether(
                [
                    Spacer(1, 1.8 * cm),
                    HRFlowable(width=8 * cm, color=AZUL, thickness=1, hAlign="LEFT"),
                    Paragraph(escape(nombre), TEXTO),
                    Paragraph(cargo, ETIQUETA),
                ]
            )
        )
    return hoja_membretada(f"Participación en {academia.nombre}", contenido)
