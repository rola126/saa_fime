"""Las rutinas (TPM): lo que se limpia y se revisa cada tanto, antes de que falle."""

from datetime import date, timedelta

from django.db import transaction
from django.db.models import Prefetch
from django.utils import timezone
from rest_framework.serializers import ValidationError

from constancias.periodos import es_inhabil, habiles_despues, recesos

from .models import Revision, Rutina, Solicitud

PARA_MEDIR = timedelta(days=30)


def siguiente(dia: date, cada: int, de=None) -> date:
    """Cuándo vuelve a tocar; si cae en fin de semana, el lunes."""
    return habiles_despues(dia + timedelta(days=cada - 1), 1, de)


def _perdidas(rutina: Rutina, toca: date, hasta: date, de: list) -> int:
    """Las veces que tocaba y no se hizo antes de ese día, en lo que se mide."""
    # shortcut: usa el «cada cuánto» de ahora; guardarlo en cada una si cambia mucho.
    desde, veces = timezone.localdate() - PARA_MEDIR, 0
    while toca < hasta:
        veces += toca >= desde and not es_inhabil(toca, de)
        toca = siguiente(toca, rutina.cada, de)
    return veces


@transaction.atomic
def hacer(rutina: Rutina, usuario, *, toca, mal, nota) -> list[Solicitud]:
    """Queda hecha, se programa la siguiente y lo que salió mal queda reportado."""
    if rutina.equipo and rutina.equipo.baja:
        raise ValidationError({"detail": "Ese equipo está de baja."})
    # Dos personas a la vez, o dos toques al botón: la segunda ya no encuentra ese día.
    programada = Rutina.objects.filter(pk=rutina.pk, toca=toca, activa=True)
    if not programada.update(toca=siguiente(timezone.localdate(), rutina.cada)):
        msg = "Alguien ya la hizo o la cambió. Vuelve a cargar la página."
        raise ValidationError({"detail": msg})
    puntos = rutina.puntos.splitlines()
    abiertas = rutina.fallas.filter(estado__in=Solicitud.ABIERTAS)
    ya = set(abiertas.values_list("punto", flat=True))
    # Al limpiar se descubre lo que está descompuesto: eso ya no es limpieza.
    limpieza = rutina.categoria == Solicitud.Categoria.LIMPIEZA
    nuevas = []
    for m in mal:
        if m["punto"] not in puntos:
            raise ValidationError({"detail": f"«{m['punto']}» no es de esta rutina."})
        if m["punto"] in ya:
            continue
        if not m["falla"]:
            raise ValidationError({"detail": f"Escribe qué tiene: {m['punto']}."})
        ya.add(m["punto"])
        nuevas.append(
            Solicitud.objects.create(
                titulo=m["falla"],
                lugar=rutina.lugar,
                equipo=rutina.equipo,
                categoria=Solicitud.Categoria.OTRO if limpieza else rutina.categoria,
                urgente=m["urgente"],
                detalle=f"Salió al hacer «{rutina.titulo}»: {m['punto']}.",
                reportada_por=usuario,
                rutina=rutina,
                punto=m["punto"],
            )
        )
    rutina.revisiones.create(
        tocaba=toca, usuario=usuario, nota=nota, mal="\n".join(m["punto"] for m in mal)
    )
    return nuevas


def _por_lugar() -> list[dict]:
    """De cada lugar, cuántas hay y van atrasadas, y cuántas veces se hizo bien."""
    hoy, de = timezone.localdate(), recesos()
    en_receso = es_inhabil(hoy, de)
    lugares: dict[str, dict] = {}
    vigentes = Rutina.objects.vigentes().order_by("lugar", "id")
    hechas = Revision.objects.filter(fecha__date__gte=hoy - PARA_MEDIR)
    for r in vigentes.prefetch_related(Prefetch("revisiones", hechas)):
        suyo = lugares.setdefault(
            r.lugar, {"lugar": r.lugar, "total": 0, "atrasadas": 0, "bien": 0, "de": 0}
        )
        suyo["total"] += 1
        inhabil = en_receso or es_inhabil(r.toca, de)
        suyo["atrasadas"] += r.toca < hoy and not inhabil
        suyo["de"] += _perdidas(r, r.toca, hoy, de)
        for v in r.revisiones.all():
            tarde = _perdidas(r, v.tocaba, timezone.localdate(v.fecha), de)
            suyo["bien"] += not tarde
            suyo["de"] += tarde or 1
    return list(lugares.values())


def _porcentaje(lugares: list[dict]) -> int | None:
    de = sum(v["de"] for v in lugares)
    return round(100 * sum(v["bien"] for v in lugares) / de) if de else None


def resumen() -> list[dict]:
    """Por lugar: cuántas hay, cuántas van atrasadas y qué tanto se hacen a tiempo."""
    return [
        {
            **{c: v[c] for c in ("lugar", "total", "atrasadas")},
            "a_tiempo": _porcentaje([v]),
        }
        for v in _por_lugar()
    ]


def a_tiempo() -> int | None:
    """De todas las veces que tocaba, en qué porcentaje se hizo a tiempo."""
    return _porcentaje(_por_lugar())
