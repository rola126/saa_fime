"""Reglas de negocio de extracurriculares: topes, aviso, liberación y reportes."""

import re
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from constancias.gestion import busca_nombre
from constancias.models import Alumno
from constancias.periodos import SEMESTRE, semestre_de

from .models import (
    ActividadAE,
    AreaAE,
    AsistenciaAE,
    InscripcionAE,
    LiberacionAE,
    SesionAE,
)

HORAS_POR_AE = 40
TOTAL_NIVELES = 6
MAX_HORAS_TOTAL = HORAS_POR_AE * TOTAL_NIVELES
MAX_LIBERACIONES_POR_SEMESTRE = 2
DIAS_REZAGO = 15
CERO = Decimal("0.00")


def periodo_actual() -> str:
    """Semestre escolar vigente (p. ej. ``2027-1``)."""
    return semestre_de(timezone.localdate())


def validar_periodo(periodo: str) -> str:
    """Comprueba que el periodo tenga formato ``YYYY-1`` o ``YYYY-2``."""
    limpio = (periodo or "").strip()
    if not re.fullmatch(SEMESTRE, limpio):
        raise ValidationError(
            {"periodo": "Usa el formato de semestre YYYY-1 o YYYY-2 (ej. 2027-1)."}
        )
    return limpio


def _num(valor: Decimal) -> float:
    """Convierte Decimal a float redondeado a 2 decimales para JSON."""
    return round(float(valor), 2)


def _fmt_horas(valor: Decimal) -> str:
    """Formatea horas quitando ceros sobrantes."""
    if valor == int(valor):
        return str(int(valor))
    return f"{valor:.2f}".rstrip("0").rstrip(".")


def carrera_permitida(alumno: Alumno, actividad: ActividadAE) -> bool:
    """True si la actividad no restringe carreras o incluye la del alumno."""
    carreras = list(actividad.carreras.all())
    if not carreras:
        return True
    suya = alumno.carrera.strip().lower()
    if not suya:
        return False
    return any(
        suya in (c.nombre.strip().lower(), c.siglas.strip().lower())
        for c in carreras
        if c.nombre or c.siglas
    )


def _armar_progreso(
    areas: list[AreaAE],
    asistidas_por_area: dict[int, Decimal],
    liberaciones: list[LiberacionAE],
    periodo: str,
) -> dict:
    """Calcula horas válidas, perdidas y niveles liberables de un alumno."""
    desglose = []
    validas_sin_tope_total = CERO
    perdidas_totales = CERO
    asistidas_totales = CERO
    area_ids_activas = {a.id for a in areas if a.activa}
    for area in areas:
        asistidas = asistidas_por_area.get(area.id, CERO)
        if area.id not in area_ids_activas and asistidas <= CERO:
            continue
        tope = Decimal(area.tope_horas)
        validas = min(asistidas, tope)
        perdidas = max(CERO, asistidas - tope)
        restantes = max(CERO, tope - validas)
        validas_sin_tope_total += validas
        perdidas_totales += perdidas
        asistidas_totales += asistidas
        desglose.append(
            {
                "area_id": area.id,
                "clave": area.clave,
                "nombre": area.nombre,
                "orden": area.orden,
                "tope_horas": area.tope_horas,
                "horas_asistidas": _num(asistidas),
                "horas_validas": _num(validas),
                "horas_perdidas": _num(perdidas),
                "horas_restantes": _num(restantes),
                "cubierta": validas >= tope,
            }
        )
    max_total = Decimal(MAX_HORAS_TOTAL)
    horas_validas_totales = min(validas_sin_tope_total, max_total)
    excedente_global = max(CERO, validas_sin_tope_total - max_total)
    perdidas_totales += excedente_global
    niveles_acreditables = min(
        TOTAL_NIVELES, int(horas_validas_totales // Decimal(HORAS_POR_AE))
    )
    liberadas_ordenadas = sorted(liberaciones, key=lambda x: x.nivel)
    niveles_liberados = len(liberadas_ordenadas)
    liberadas_en_periodo = sum(1 for x in liberadas_ordenadas if x.periodo == periodo)
    cupo_semestre_restante = max(
        0, MAX_LIBERACIONES_POR_SEMESTRE - liberadas_en_periodo
    )
    pendientes_por_liberar = max(0, niveles_acreditables - niveles_liberados)
    restantes_totales = max(0, TOTAL_NIVELES - niveles_liberados)
    liberables_ahora = min(
        pendientes_por_liberar, cupo_semestre_restante, restantes_totales
    )
    siguiente_nivel = (
        niveles_liberados + 1 if niveles_liberados < TOTAL_NIVELES else None
    )
    if siguiente_nivel is None:
        horas_para_siguiente = CERO
    else:
        meta_siguiente = Decimal(siguiente_nivel * HORAS_POR_AE)
        horas_para_siguiente = max(CERO, meta_siguiente - horas_validas_totales)
    return {
        "periodo": periodo,
        "horas_por_ae": HORAS_POR_AE,
        "total_niveles": TOTAL_NIVELES,
        "max_horas_total": MAX_HORAS_TOTAL,
        "max_liberaciones_por_semestre": MAX_LIBERACIONES_POR_SEMESTRE,
        "horas_asistidas_totales": _num(asistidas_totales),
        "horas_validas_totales": _num(horas_validas_totales),
        "horas_perdidas_totales": _num(perdidas_totales),
        "niveles_acreditables": niveles_acreditables,
        "niveles_liberados": niveles_liberados,
        "liberadas_en_periodo": liberadas_en_periodo,
        "cupo_semestre_restante": cupo_semestre_restante,
        "pendientes_por_liberar": pendientes_por_liberar,
        "liberables_ahora": liberables_ahora,
        "siguiente_nivel": siguiente_nivel,
        "siguiente_clave": f"AE{siguiente_nivel}" if siguiente_nivel else "",
        "horas_para_siguiente": _num(horas_para_siguiente),
        "areas": desglose,
        "liberadas": [
            {
                "id": lib.id,
                "folio": lib.folio,
                "nivel": lib.nivel,
                "clave": lib.clave,
                "periodo": lib.periodo,
                "horas_acumuladas": _num(lib.horas_acumuladas),
                "liberada_en": lib.liberada_en,
            }
            for lib in liberadas_ordenadas
        ],
    }


def _mapa_progreso(
    alumnos: list[Alumno], periodo: str
) -> tuple[dict[int, dict], dict[int, object], list[AreaAE]]:
    """Calcula el progreso de muchos alumnos en O(N) consultas fijas."""
    areas = list(AreaAE.objects.all().order_by("orden", "nombre"))
    if not alumnos:
        return {}, {}, areas
    ids = [a.id for a in alumnos]
    asistidas: dict[int, dict[int, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    ultima_actividad: dict[int, object] = {}

    filas_asist = (
        AsistenciaAE.objects.filter(
            asistio=True,
            inscripcion__alumno_id__in=ids,
            inscripcion__estado=InscripcionAE.Estado.ACTIVA,
            inscripcion__actividad__estado=ActividadAE.Estado.APROBADA,
        )
        .values("inscripcion__alumno_id", "inscripcion__actividad__area_id")
        .annotate(total=Sum("horas_acreditadas"), ultima=Max("registrada_en"))
    )
    for fila in filas_asist:
        aid = fila["inscripcion__alumno_id"]
        area_id = fila["inscripcion__actividad__area_id"]
        asistidas[aid][area_id] += fila["total"] or CERO
        ult = fila["ultima"]
        if ult and (aid not in ultima_actividad or ult > ultima_actividad[aid]):
            ultima_actividad[aid] = ult

    filas_insc = (
        InscripcionAE.objects.filter(
            alumno_id__in=ids, estado=InscripcionAE.Estado.ACTIVA
        )
        .values("alumno_id")
        .annotate(ultima=Max("inscrita_en"))
    )
    for fila in filas_insc:
        aid = fila["alumno_id"]
        ult = fila["ultima"]
        if ult and (aid not in ultima_actividad or ult > ultima_actividad[aid]):
            ultima_actividad[aid] = ult

    libs_por_alumno: dict[int, list[LiberacionAE]] = defaultdict(list)
    for lib in LiberacionAE.objects.filter(alumno_id__in=ids).order_by("nivel"):
        libs_por_alumno[lib.alumno_id].append(lib)

    mapa = {
        alumno.id: _armar_progreso(
            areas, asistidas[alumno.id], libs_por_alumno[alumno.id], periodo
        )
        for alumno in alumnos
    }
    return mapa, ultima_actividad, areas


def progreso_alumno(alumno: Alumno, periodo: str | None = None) -> dict:
    """Devuelve el progreso completo de un alumno en las áreas y niveles AE1..AE6."""
    semestre = validar_periodo(periodo) if periodo else periodo_actual()
    mapa, _, _ = _mapa_progreso([alumno], semestre)
    return mapa[alumno.id]


def aviso_tope_area(
    alumno: Alumno, actividad: ActividadAE, progreso: dict | None = None
) -> str:
    """Genera el aviso cuando el área o el total ya están cubiertos; nunca bloquea."""
    prog = progreso if progreso is not None else progreso_alumno(alumno)
    if Decimal(str(prog["horas_validas_totales"])) >= Decimal(MAX_HORAS_TOTAL):
        return (
            f"Ya cubriste las {MAX_HORAS_TOTAL} horas extracurriculares "
            "(AE1 a AE6). Puedes inscribirte si gustas, pero estas horas "
            "adicionales no se contabilizarán."
        )
    area_info = next(
        (a for a in prog["areas"] if a["area_id"] == actividad.area_id), None
    )
    if not area_info:
        return ""
    restantes = Decimal(str(area_info["horas_restantes"]))
    tope = area_info["tope_horas"]
    nombre = area_info["nombre"]
    if restantes <= CERO:
        return (
            f"Ya cubriste las {tope} horas de {nombre}. Puedes inscribirte si "
            "gustas, pero estas horas adicionales no se contabilizarán."
        )
    if actividad.horas_valor > restantes:
        rest_txt = _fmt_horas(restantes)
        act_txt = _fmt_horas(actividad.horas_valor)
        return (
            f"Te faltan {rest_txt} h para cubrir {nombre}; de esta actividad "
            f"({act_txt} h) solo se contabilizarán hasta {rest_txt} h y el "
            "excedente se perderá."
        )
    return ""


@transaction.atomic
def inscribir_alumno(
    alumno: Alumno,
    actividad: ActividadAE,
    *,
    por=None,
    desde_portal: bool = False,
) -> tuple[InscripcionAE, str]:
    """Inscribe a un alumno en actividad aprobada; avisa sin bloquear por tope."""
    actividad = ActividadAE.objects.select_for_update().get(pk=actividad.pk)
    alumno = Alumno.objects.select_for_update().get(pk=alumno.pk)
    if actividad.estado != ActividadAE.Estado.APROBADA:
        raise ValidationError("Solo puedes inscribirte en actividades aprobadas.")
    if desde_portal:
        if alumno.estado != Alumno.Estado.ACTIVO:
            raise ValidationError(
                "Solo los alumnos activos pueden inscribirse en línea."
            )
        hoy = timezone.localdate()
        if (
            actividad.fecha_limite_inscripcion
            and hoy > actividad.fecha_limite_inscripcion
        ):
            raise ValidationError(
                "La fecha límite de inscripción para esta actividad ya pasó."
            )
    if not carrera_permitida(alumno, actividad):
        raise ValidationError("Esta actividad no está abierta para esa carrera.")
    existente = InscripcionAE.objects.filter(alumno=alumno, actividad=actividad).first()
    if existente and existente.estado == InscripcionAE.Estado.ACTIVA:
        raise ValidationError("El alumno ya está inscrito en esta actividad.")
    if actividad.cupo_maximo is not None:
        activas = InscripcionAE.objects.filter(
            actividad=actividad, estado=InscripcionAE.Estado.ACTIVA
        ).count()
        if activas >= actividad.cupo_maximo:
            raise ValidationError("Esta actividad ya llenó su cupo.")
    aviso = aviso_tope_area(alumno, actividad)
    if existente:
        existente.estado = InscripcionAE.Estado.ACTIVA
        existente.cancelada_en = None
        existente.aviso_emitido = aviso
        existente.inscrita_por = por
        existente.save(
            update_fields=[
                "estado",
                "cancelada_en",
                "aviso_emitido",
                "inscrita_por",
            ]
        )
        return existente, aviso
    inscripcion = InscripcionAE.objects.create(
        alumno=alumno,
        actividad=actividad,
        estado=InscripcionAE.Estado.ACTIVA,
        inscrita_por=por,
        aviso_emitido=aviso,
    )
    return inscripcion, aviso


def cancelar_inscripcion(
    inscripcion: InscripcionAE, *, desde_portal: bool = False
) -> InscripcionAE:
    """Cancela una inscripción; desde portal impide si ya hay asistencia acreditada."""
    if inscripcion.estado == InscripcionAE.Estado.CANCELADA:
        raise ValidationError("Esta inscripción ya está cancelada.")
    if (
        desde_portal
        and AsistenciaAE.objects.filter(inscripcion=inscripcion, asistio=True).exists()
    ):
        raise ValidationError(
            "No puedes cancelar esta inscripción porque ya tienes asistencias "
            "acreditadas."
        )
    inscripcion.estado = InscripcionAE.Estado.CANCELADA
    inscripcion.cancelada_en = timezone.now()
    inscripcion.save(update_fields=["estado", "cancelada_en"])
    return inscripcion


@transaction.atomic
def registrar_asistencias(
    sesion: SesionAE, registros: list[dict], usuario
) -> list[AsistenciaAE]:
    """Registra o actualiza asistencia de varios inscritos en una sesión."""
    guardadas: list[AsistenciaAE] = []
    ids_insc = [r["inscripcion"] for r in registros]
    inscripciones = {
        i.id: i
        for i in InscripcionAE.objects.filter(
            pk__in=ids_insc,
            actividad_id=sesion.actividad_id,
            estado=InscripcionAE.Estado.ACTIVA,
        )
    }
    for reg in registros:
        insc_id = reg["inscripcion"]
        inscripcion = inscripciones.get(insc_id)
        if not inscripcion:
            raise ValidationError(
                f"La inscripción {insc_id} no está activa en esta actividad."
            )
        asistio = bool(reg.get("asistio", False))
        if not asistio:
            horas = CERO
        else:
            crudo = reg.get("horas_acreditadas")
            horas = Decimal(str(crudo)) if crudo is not None else sesion.horas_valor
            if horas < CERO or horas > sesion.horas_valor:
                raise ValidationError(
                    "Las horas acreditadas deben estar entre 0 y "
                    f"{_fmt_horas(sesion.horas_valor)} h para esta sesión."
                )
        asist, _ = AsistenciaAE.objects.update_or_create(
            inscripcion=inscripcion,
            sesion=sesion,
            defaults={
                "asistio": asistio,
                "horas_acreditadas": horas,
                "observacion": (reg.get("observacion") or "").strip()[:200],
                "registrada_por": usuario,
            },
        )
        guardadas.append(asist)
    return guardadas


@transaction.atomic
def liberar_alumnos(
    alumnos_ids: list[int],
    periodo: str,
    usuario,
    *,
    cantidad: int = 1,
    observaciones: str = "",
) -> list[LiberacionAE]:
    """Libera 1 o 2 niveles AE consecutivos por alumno respetando el tope semestral."""
    semestre = validar_periodo(periodo)
    if cantidad < 1 or cantidad > MAX_LIBERACIONES_POR_SEMESTRE:
        raise ValidationError(
            {
                "cantidad": (
                    f"Solo puedes liberar entre 1 y {MAX_LIBERACIONES_POR_SEMESTRE} "
                    "materias por semestre."
                )
            }
        )
    ids_unicos = sorted(set(alumnos_ids))
    if not ids_unicos:
        raise ValidationError({"alumnos": "Selecciona al menos un alumno."})
    alumnos = list(
        Alumno.objects.select_for_update().filter(pk__in=ids_unicos).order_by("pk")
    )
    if len(alumnos) != len(ids_unicos):
        raise ValidationError({"alumnos": "Uno o más alumnos no existen."})
    creadas: list[LiberacionAE] = []
    obs = (observaciones or "").strip()[:250]
    for alumno in alumnos:
        prog = progreso_alumno(alumno, semestre)
        actuales = prog["niveles_liberados"]
        if actuales >= TOTAL_NIVELES:
            raise ValidationError(
                f"{alumno.nombre} ({alumno.matricula}) ya liberó AE1 a AE6."
            )
        if prog["cupo_semestre_restante"] < cantidad:
            raise ValidationError(
                f"{alumno.nombre} ({alumno.matricula}) ya alcanzó el máximo de "
                f"{MAX_LIBERACIONES_POR_SEMESTRE} liberaciones en el semestre "
                f"{semestre}."
            )
        if prog["pendientes_por_liberar"] < cantidad:
            faltan = prog["horas_para_siguiente"]
            raise ValidationError(
                f"{alumno.nombre} ({alumno.matricula}) no tiene horas válidas "
                f"suficientes para liberar {cantidad} AE (le faltan {faltan} h "
                "para el siguiente nivel)."
            )
        horas_acum = Decimal(str(prog["horas_validas_totales"]))
        for paso in range(1, cantidad + 1):
            creadas.append(
                LiberacionAE.objects.create(
                    alumno=alumno,
                    nivel=actuales + paso,
                    periodo=semestre,
                    horas_acumuladas=horas_acum,
                    desglose_areas=prog["areas"],
                    liberada_por=usuario,
                    observaciones=obs,
                )
            )
    return creadas


def _alumnos_base(carrera: str = "", q: str = "", solo_activos: bool = False):
    """QuerySet base de alumnos filtrado por carrera, búsqueda y estado."""
    qs = Alumno.objects.all()
    if solo_activos:
        qs = qs.filter(estado=Alumno.Estado.ACTIVO)
    if carrera := carrera.strip():
        qs = qs.filter(carrera__iexact=carrera)
    if q := q.strip()[:60]:
        qs = qs.filter(Q(matricula__icontains=q) | busca_nombre("nombre", q))
    return qs.order_by("carrera", "nombre")


def candidatos_liberacion(periodo: str | None = None, carrera: str = "") -> dict:
    """Alumnos con al menos un nivel AE listo para liberar en el semestre."""
    semestre = validar_periodo(periodo) if periodo else periodo_actual()
    con_horas = set(
        AsistenciaAE.objects.filter(
            asistio=True,
            inscripcion__estado=InscripcionAE.Estado.ACTIVA,
            inscripcion__actividad__estado=ActividadAE.Estado.APROBADA,
        ).values_list("inscripcion__alumno_id", flat=True)
    )
    alumnos = list(
        _alumnos_base(carrera=carrera).filter(pk__in=con_horas) if con_horas else []
    )
    mapa, _, _ = _mapa_progreso(alumnos, semestre)
    candidatos = []
    for alumno in alumnos:
        prog = mapa[alumno.id]
        if prog["liberables_ahora"] < 1:
            continue
        candidatos.append(
            {
                "alumno_id": alumno.id,
                "matricula": alumno.matricula,
                "nombre": alumno.nombre,
                "carrera": alumno.carrera,
                "semestre": alumno.semestre,
                "horas_validas_totales": prog["horas_validas_totales"],
                "horas_perdidas_totales": prog["horas_perdidas_totales"],
                "niveles_liberados": prog["niveles_liberados"],
                "liberadas_en_periodo": prog["liberadas_en_periodo"],
                "cupo_semestre_restante": prog["cupo_semestre_restante"],
                "liberables_ahora": prog["liberables_ahora"],
                "siguiente_clave": prog["siguiente_clave"],
                "siguientes_claves": [
                    f"AE{prog['niveles_liberados'] + i}"
                    for i in range(1, prog["liberables_ahora"] + 1)
                ],
                "areas": prog["areas"],
            }
        )
    return {
        "periodo": semestre,
        "max_por_semestre": MAX_LIBERACIONES_POR_SEMESTRE,
        "total": len(candidatos),
        "candidatos": candidatos,
    }


def avance_alumnos(periodo: str | None = None, carrera: str = "", q: str = "") -> dict:
    """Resumen de avance global por carrera, por área y por alumno."""
    semestre = validar_periodo(periodo) if periodo else periodo_actual()
    alumnos = list(_alumnos_base(carrera=carrera, q=q))
    mapa, _, areas = _mapa_progreso(alumnos, semestre)
    por_carrera: dict[str, dict] = {}
    por_area: dict[int, dict] = {
        a.id: {
            "area_id": a.id,
            "clave": a.clave,
            "nombre": a.nombre,
            "tope_horas": a.tope_horas,
            "horas_validas": CERO,
            "horas_perdidas": CERO,
            "alumnos_cubiertos": 0,
        }
        for a in areas
        if a.activa
    }
    filas_alumnos = []
    for alumno in alumnos:
        prog = mapa[alumno.id]
        car = alumno.carrera or "Sin carrera"
        res_c = por_carrera.setdefault(
            car,
            {
                "carrera": car,
                "alumnos": 0,
                "con_horas": 0,
                "horas_validas": CERO,
                "horas_perdidas": CERO,
                "liberaciones": 0,
                "completos": 0,
                "listos_liberar": 0,
            },
        )
        res_c["alumnos"] += 1
        hv = Decimal(str(prog["horas_validas_totales"]))
        hp = Decimal(str(prog["horas_perdidas_totales"]))
        if hv > CERO:
            res_c["con_horas"] += 1
        res_c["horas_validas"] += hv
        res_c["horas_perdidas"] += hp
        res_c["liberaciones"] += prog["niveles_liberados"]
        if prog["niveles_liberados"] >= TOTAL_NIVELES:
            res_c["completos"] += 1
        if prog["liberables_ahora"] >= 1:
            res_c["listos_liberar"] += 1
        for area_info in prog["areas"]:
            if area_info["area_id"] in por_area:
                pa = por_area[area_info["area_id"]]
                pa["horas_validas"] += Decimal(str(area_info["horas_validas"]))
                pa["horas_perdidas"] += Decimal(str(area_info["horas_perdidas"]))
                if area_info["cubierta"]:
                    pa["alumnos_cubiertos"] += 1
        filas_alumnos.append(
            {
                "alumno_id": alumno.id,
                "matricula": alumno.matricula,
                "nombre": alumno.nombre,
                "carrera": alumno.carrera,
                "semestre": alumno.semestre,
                "estado": alumno.estado,
                "horas_validas_totales": prog["horas_validas_totales"],
                "horas_perdidas_totales": prog["horas_perdidas_totales"],
                "niveles_liberados": prog["niveles_liberados"],
                "liberables_ahora": prog["liberables_ahora"],
                "areas": prog["areas"],
            }
        )
    resumen_carreras = sorted(
        (
            {
                **c,
                "horas_validas": _num(c["horas_validas"]),
                "horas_perdidas": _num(c["horas_perdidas"]),
                "promedio_horas": _num(c["horas_validas"] / c["alumnos"])
                if c["alumnos"]
                else 0,
            }
            for c in por_carrera.values()
        ),
        key=lambda x: x["carrera"],
    )
    resumen_areas = [
        {
            **a,
            "horas_validas": _num(a["horas_validas"]),
            "horas_perdidas": _num(a["horas_perdidas"]),
        }
        for a in por_area.values()
    ]
    return {
        "periodo": semestre,
        "total_alumnos": len(filas_alumnos),
        "resumen_por_carrera": resumen_carreras,
        "resumen_por_area": resumen_areas,
        "alumnos": filas_alumnos,
    }


def alumnos_en_rezago(periodo: str | None = None, carrera: str = "") -> dict:
    """Alumnos activos con >15 días sin actividad o sin horas acreditadas."""
    semestre = validar_periodo(periodo) if periodo else periodo_actual()
    alumnos = list(_alumnos_base(carrera=carrera, solo_activos=True))
    mapa, ultima_act, _ = _mapa_progreso(alumnos, semestre)
    ahora = timezone.now()
    limite = ahora - timedelta(days=DIAS_REZAGO)
    rezagados = []
    por_carrera: dict[str, int] = defaultdict(int)
    for alumno in alumnos:
        prog = mapa[alumno.id]
        if (
            prog["niveles_liberados"] >= TOTAL_NIVELES
            or prog["horas_validas_totales"] >= MAX_HORAS_TOTAL
        ):
            continue
        ultima = ultima_act.get(alumno.id)
        sin_horas = prog["horas_validas_totales"] <= 0
        inactivo = ultima is None or ultima < limite
        if not (sin_horas or inactivo):
            continue
        dias_inactivo = (ahora - ultima).days if ultima else None
        car = alumno.carrera or "Sin carrera"
        por_carrera[car] += 1
        motivo = (
            "Sin horas acreditadas"
            if sin_horas and ultima is None
            else f"Más de {DIAS_REZAGO} días sin actividad"
            if inactivo
            else "Sin horas acreditadas"
        )
        rezagados.append(
            {
                "alumno_id": alumno.id,
                "matricula": alumno.matricula,
                "nombre": alumno.nombre,
                "carrera": alumno.carrera,
                "semestre": alumno.semestre,
                "horas_validas_totales": prog["horas_validas_totales"],
                "niveles_liberados": prog["niveles_liberados"],
                "ultima_actividad": ultima,
                "dias_inactivo": dias_inactivo,
                "motivo": motivo,
            }
        )
    return {
        "periodo": semestre,
        "dias_umbral": DIAS_REZAGO,
        "total": len(rezagados),
        "por_carrera": [
            {"carrera": k, "total": v} for k, v in sorted(por_carrera.items())
        ],
        "alumnos": rezagados,
    }


def resumen_modulo(periodo: str | None = None) -> dict:
    """Indicadores rápidos para pantalla principal e Inicio."""
    semestre = validar_periodo(periodo) if periodo else periodo_actual()
    act_qs = ActividadAE.objects.all()
    pendientes = act_qs.filter(estado=ActividadAE.Estado.PENDIENTE).count()
    aprobadas = act_qs.filter(estado=ActividadAE.Estado.APROBADA).count()
    inscripciones = InscripcionAE.objects.filter(
        estado=InscripcionAE.Estado.ACTIVA
    ).count()
    liberaciones = LiberacionAE.objects.filter(periodo=semestre).count()
    areas = list(
        AreaAE.objects.annotate(
            actividades_aprobadas=Count(
                "actividades",
                filter=Q(actividades__estado=ActividadAE.Estado.APROBADA),
            )
        ).order_by("orden", "nombre")
    )
    cand = candidatos_liberacion(semestre)
    rez = alumnos_en_rezago(semestre)
    return {
        "periodo": semestre,
        "actividades_pendientes": pendientes,
        "actividades_aprobadas": aprobadas,
        "inscripciones_activas": inscripciones,
        "liberaciones_periodo": liberaciones,
        "candidatos_liberacion": cand["total"],
        "en_rezago": rez["total"],
        "areas": [
            {
                "id": a.id,
                "clave": a.clave,
                "nombre": a.nombre,
                "tope_horas": a.tope_horas,
                "activa": a.activa,
                "actividades_aprobadas": a.actividades_aprobadas,
            }
            for a in areas
        ],
    }


def para_portal(alumno: Alumno) -> dict:
    """Datos completos de Extracurriculares para la página del alumno."""
    semestre = periodo_actual()
    hoy = timezone.localdate()
    prog = progreso_alumno(alumno, semestre)

    inscripciones_qs = (
        InscripcionAE.objects.filter(alumno=alumno, estado=InscripcionAE.Estado.ACTIVA)
        .select_related("actividad", "actividad__area")
        .prefetch_related("actividad__sesiones", "asistencias")
        .order_by("-inscrita_en", "-id")
    )
    inscripciones_por_act = {}
    mis_inscripciones = []
    for insc in inscripciones_qs:
        inscripciones_por_act[insc.actividad_id] = insc
        asists = [a for a in insc.asistencias.all() if a.asistio]
        horas_acred = sum((a.horas_acreditadas for a in asists), CERO)
        mis_inscripciones.append(
            {
                "id": insc.id,
                "actividad_id": insc.actividad_id,
                "actividad_nombre": insc.actividad.nombre,
                "area_nombre": insc.actividad.area.nombre,
                "periodo": insc.actividad.periodo,
                "modalidad": insc.actividad.modalidad,
                "fecha_inicio": insc.actividad.fecha_inicio,
                "fecha_fin": insc.actividad.fecha_fin,
                "horas_valor": _num(insc.actividad.horas_valor),
                "horas_acreditadas": _num(horas_acred),
                "sesiones_asistidas": len(asists),
                "sesiones_totales": insc.actividad.sesiones.count(),
                "puede_cancelar": len(asists) == 0,
                "aviso_emitido": insc.aviso_emitido,
            }
        )

    catalogo_qs = (
        ActividadAE.objects.sin_programa()
        .filter(estado=ActividadAE.Estado.APROBADA, fecha_fin__gte=hoy)
        .select_related("area")
        .prefetch_related("carreras")
        .annotate(
            inscritos_activos=Count(
                "inscripciones",
                filter=Q(inscripciones__estado=InscripcionAE.Estado.ACTIVA),
            )
        )
        .order_by("fecha_inicio", "nombre")
    )
    disponibles = []
    for act in catalogo_qs:
        if not carrera_permitida(alumno, act):
            continue
        cupo_disp = (
            max(0, act.cupo_maximo - act.inscritos_activos)
            if act.cupo_maximo is not None
            else None
        )
        limite_ok = (
            act.fecha_limite_inscripcion is None or hoy <= act.fecha_limite_inscripcion
        )
        disponibles.append(
            {
                "id": act.id,
                "area_id": act.area_id,
                "area_nombre": act.area.nombre,
                "nombre": act.nombre,
                "descripcion": act.descripcion,
                "periodo": act.periodo,
                "horas_valor": _num(act.horas_valor),
                "modalidad": act.modalidad,
                "ubicacion": act.ubicacion,
                "link_virtual": act.link_virtual,
                "fecha_inicio": act.fecha_inicio,
                "fecha_fin": act.fecha_fin,
                "fecha_limite_inscripcion": act.fecha_limite_inscripcion,
                "cupo_maximo": act.cupo_maximo,
                "cupo_disponible": cupo_disp,
                "requisitos": act.requisitos,
                "costo": f"{act.costo:.2f}",
                "con_programa": bool(act.con_programa),
                "inscrito": act.id in inscripciones_por_act,
                "inscripcion_abierta": limite_ok
                and alumno.estado == Alumno.Estado.ACTIVO,
                "aviso_tope": aviso_tope_area(alumno, act, prog),
            }
        )

    return {
        "progreso": prog,
        "inscripciones": mis_inscripciones,
        "disponibles": disponibles,
    }
