"""Lógica de disponibilidad, choques con clases, flujo y resumen de reservas."""

from datetime import date, time

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from constancias.periodos import es_inhabil, semestre_de
from horarios.models import ENTRADA, MINUTOS, Armado, Hora

from .models import Recurso, Reserva


def _hhmm(minutos: int) -> str:
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def _minutos(valor: time) -> int:
    return valor.hour * 60 + valor.minute


def _periodo_de_fecha(fecha: date) -> str:
    """Devuelve el periodo escolar de ``fecha``, o verano si cae en julio."""
    if fecha.month == 7:  # noqa: PLR2004
        return f"{fecha.year}-1V"
    return semestre_de(fecha)


def clases_en_dia(recurso: Recurso, fecha: date) -> list[dict]:
    """Clases del horario que ocupan el salón ligado ese día de la semana."""
    if not recurso.salon_id or fecha.isoweekday() > 6 or es_inhabil(fecha):  # noqa: PLR2004
        return []
    periodo = _periodo_de_fecha(fecha)
    publicado = Armado.objects.filter(periodo=periodo, publicado__isnull=False).exists()
    qs = Hora.objects.filter(
        salon_id=recurso.salon_id,
        dia=fecha.isoweekday(),
        clase__grupo__periodo=periodo,
    ).select_related(
        "clase__materia",
        "clase__grupo__plan__carrera",
        "clase__docente",
    )
    if not publicado:
        qs = qs.filter(automatica=False)

    # Agrupa clases equivalentes compartidas en el mismo salón y hora.
    bloques: dict[tuple[int, int], dict] = {}
    for h in qs.order_by("numero", "id"):
        clave = (h.numero, h.clase.materia_id)
        grupo = str(h.clase.grupo)
        if clave in bloques:
            if grupo not in bloques[clave]["grupos"]:
                bloques[clave]["grupos"].append(grupo)
            continue
        ini_min = ENTRADA + (h.numero - 1) * MINUTOS
        fin_min = ini_min + MINUTOS
        bloques[clave] = {
            "tipo": "clase",
            "inicio": _hhmm(ini_min),
            "fin": _hhmm(fin_min),
            "ini_min": ini_min,
            "fin_min": fin_min,
            "materia": h.clase.materia.nombre,
            "grupos": [grupo],
            "docente": h.clase.docente.nombre if h.clase.docente else "",
        }

    resultado = []
    for item in sorted(bloques.values(), key=lambda x: x["ini_min"]):
        grupos_txt = ", ".join(item["grupos"])
        resultado.append(
            {
                "tipo": "clase",
                "inicio": item["inicio"],
                "fin": item["fin"],
                "ini_min": item["ini_min"],
                "fin_min": item["fin_min"],
                "detalle": f"Clase: {item['materia']} ({grupos_txt})",
                "docente": item["docente"],
            }
        )
    return resultado


def disponibilidad_del_dia(
    recurso: Recurso, fecha: date, excluir_id: int | None = None
) -> dict:
    """Bloques ocupados (clases y reservas activas) de un recurso en una fecha."""
    ocupados = [
        {k: v for k, v in c.items() if k not in ("ini_min", "fin_min")}
        for c in clases_en_dia(recurso, fecha)
    ]
    reservas = (
        Reserva.objects.filter(recurso=recurso, fecha=fecha, estado__in=Reserva.OCUPAN)
        .select_related("solicitante")
        .order_by("hora_inicio", "id")
    )
    if excluir_id is not None:
        reservas = reservas.exclude(pk=excluir_id)
    for r in reservas:
        ocupados.append(
            {
                "tipo": "reserva",
                "id": r.pk,
                "folio": r.folio,
                "inicio": r.hora_inicio.strftime("%H:%M"),
                "fin": r.hora_fin.strftime("%H:%M"),
                "estado": r.estado,
                "estado_texto": r.get_estado_display(),
                "detalle": f"{r.folio}: {r.motivo}",
                "quien": r.quien,
            }
        )
    ocupados.sort(key=lambda x: (x["inicio"], x["fin"]))
    return {
        "recurso": recurso.pk,
        "recurso_nombre": recurso.nombre,
        "fecha": fecha.isoformat(),
        "es_inhabil": es_inhabil(fecha),
        "ocupados": ocupados,
    }


def detectar_conflictos(
    recurso: Recurso,
    fecha: date,
    hora_inicio: time,
    hora_fin: time,
    excluir_id: int | None = None,
) -> list[dict]:
    """Encuentra empalmes con clases del horario o con otras reservas activas."""
    r_ini, r_fin = _minutos(hora_inicio), _minutos(hora_fin)
    conflictos = []
    for c in clases_en_dia(recurso, fecha):
        if r_ini < c["fin_min"] and c["ini_min"] < r_fin:
            conflictos.append(c)

    qs = Reserva.objects.filter(
        recurso=recurso,
        fecha=fecha,
        estado__in=Reserva.OCUPAN,
        hora_inicio__lt=hora_fin,
        hora_fin__gt=hora_inicio,
    ).select_related("solicitante")
    if excluir_id is not None:
        qs = qs.exclude(pk=excluir_id)
    for r in qs:
        conflictos.append(
            {
                "tipo": "reserva",
                "inicio": r.hora_inicio.strftime("%H:%M"),
                "fin": r.hora_fin.strftime("%H:%M"),
                "detalle": f"{r.folio}: {r.motivo}",
            }
        )
    return conflictos


def _validar_reserva(
    recurso: Recurso,
    fecha: date,
    hora_inicio: time,
    hora_fin: time,
    asistentes: int | None,
    excluir_id: int | None = None,
) -> None:
    if not recurso.activo:
        raise serializers.ValidationError(
            {"recurso": ["Este espacio o recurso está desactivado."]}
        )
    if hora_fin <= hora_inicio:
        raise serializers.ValidationError(
            {"hora_fin": ["La hora de fin debe ser posterior a la de inicio."]}
        )
    if recurso.capacidad and asistentes and asistentes > recurso.capacidad:
        raise serializers.ValidationError(
            {
                "asistentes": [
                    f"Supera la capacidad del espacio ({recurso.capacidad} personas)."
                ]
            }
        )
    conflictos = detectar_conflictos(recurso, fecha, hora_inicio, hora_fin, excluir_id)
    if conflictos:
        mensajes = [
            f"Conflicto con {c['detalle']} ({c['inicio']} a {c['fin']})."
            for c in conflictos
        ]
        raise serializers.ValidationError({"non_field_errors": mensajes})


@transaction.atomic
def crear_reserva(datos: dict, usuario, es_gestor: bool) -> Reserva:
    """Crea una reserva bloqueando el recurso para evitar empalmes simultáneos."""
    recurso = Recurso.objects.select_for_update().get(pk=datos["recurso"].pk)
    _validar_reserva(
        recurso,
        datos["fecha"],
        datos["hora_inicio"],
        datos["hora_fin"],
        datos.get("asistentes"),
    )
    auto_aprobar = es_gestor or not recurso.requiere_autorizacion
    estado = Reserva.Estado.APROBADA if auto_aprobar else Reserva.Estado.PENDIENTE
    return Reserva.objects.create(
        **{
            **datos,
            "recurso": recurso,
            "solicitante": usuario,
            "estado": estado,
            "autorizada_por": usuario if es_gestor else None,
            "autorizada_en": timezone.now() if es_gestor else None,
        }
    )


@transaction.atomic
def actualizar_reserva(reserva: Reserva, datos: dict) -> Reserva:
    """Actualiza datos de una reserva revalidando capacidad y disponibilidad."""
    recurso_obj = datos.get("recurso") or reserva.recurso
    recurso = Recurso.objects.select_for_update().get(pk=recurso_obj.pk)
    fecha = datos.get("fecha", reserva.fecha)
    hora_inicio = datos.get("hora_inicio", reserva.hora_inicio)
    hora_fin = datos.get("hora_fin", reserva.hora_fin)
    asistentes = datos.get("asistentes", reserva.asistentes)
    _validar_reserva(
        recurso, fecha, hora_inicio, hora_fin, asistentes, excluir_id=reserva.pk
    )
    for campo, valor in datos.items():
        setattr(reserva, campo, valor)
    reserva.recurso = recurso
    reserva.save()
    return reserva


@transaction.atomic
def aprobar_reserva(reserva: Reserva, usuario) -> Reserva:
    """Aprueba una reserva pendiente verificando que no haya nuevos choques."""
    recurso = Recurso.objects.select_for_update().get(pk=reserva.recurso_id)
    reserva.refresh_from_db()
    if reserva.estado != Reserva.Estado.PENDIENTE:
        raise serializers.ValidationError(
            {"non_field_errors": ["Solo se pueden aprobar reservas pendientes."]}
        )
    _validar_reserva(
        recurso,
        reserva.fecha,
        reserva.hora_inicio,
        reserva.hora_fin,
        reserva.asistentes,
        excluir_id=reserva.pk,
    )
    reserva.estado = Reserva.Estado.APROBADA
    reserva.autorizada_por = usuario
    reserva.autorizada_en = timezone.now()
    reserva.save(update_fields=["estado", "autorizada_por", "autorizada_en"])
    return reserva


def resumen_modulo(usuario) -> dict:
    """Indicadores rápidos para pantallas del módulo e Inicio."""
    hoy = timezone.localdate()
    en_uso_qs = list(Reserva.objects.filter(estado=Reserva.Estado.EN_USO))
    return {
        "recursos_activos": Recurso.objects.filter(activo=True).count(),
        "pendientes": Reserva.objects.filter(estado=Reserva.Estado.PENDIENTE).count(),
        "hoy_aprobadas": Reserva.objects.filter(
            fecha=hoy, estado__in=(Reserva.Estado.APROBADA, Reserva.Estado.EN_USO)
        ).count(),
        "en_uso": len(en_uso_qs),
        "retrasadas": sum(1 for r in en_uso_qs if r.retrasada),
        "mis_activas": Reserva.objects.filter(
            solicitante=usuario, fecha__gte=hoy, estado__in=Reserva.OCUPAN
        ).count(),
    }
