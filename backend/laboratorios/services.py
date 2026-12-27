"""Reglas de negocio de préstamos de laboratorios y adeudos de material."""

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.serializers import ValidationError

from acceso.modulos import encendidos
from constancias.models import Alumno

from .models import Material, Prestamo


def disponibles_de(material: Material) -> int:
    """Cuántas piezas quedan libres del material."""
    ocupados = (
        Prestamo.objects.filter(
            material=material, estado__in=Prestamo.ABIERTOS
        ).aggregate(suma=Sum("cantidad"))["suma"]
        or 0
    )
    return max(0, material.total - ocupados)


@transaction.atomic
def prestar(
    *,
    material: Material,
    cantidad: int,
    fecha_limite,
    usuario,
    alumno=None,
    empleado=None,
    notas: str = "",
) -> Prestamo:
    """Registra un préstamo descontando disponibilidad con candado."""
    material = Material.objects.select_for_update().get(pk=material.pk)
    if not material.activo:
        raise ValidationError({"material": "Ese material ya no está en uso."})
    libres = disponibles_de(material)
    if cantidad > libres:
        msg = f"Solo hay {libres} disponible(s) de {material.nombre}."
        raise ValidationError({"cantidad": msg})
    return Prestamo.objects.create(
        material=material,
        cantidad=cantidad,
        alumno=alumno,
        empleado=empleado,
        fecha_limite=fecha_limite,
        prestado_por=usuario,
        notas=notas,
    )


@transaction.atomic
def devolver(
    prestamo: Prestamo,
    usuario,
    *,
    estado: str,
    cantidad: int | None = None,
    nota: str = "",
    reportar_falla: bool = False,
) -> Prestamo:
    """Registra la devolución (o daño/extravío) y opcionalmente abre una falla.

    Si regresa una parte, esa queda en un préstamo aparte y lo que falta, en el suyo.
    """
    prestamo = (
        Prestamo.objects.select_for_update(of=("self",))
        .select_related("material__equipo")
        .get(pk=prestamo.pk)
    )
    if prestamo.estado != Prestamo.Estado.PRESTADO:
        msg = "Este préstamo ya no está pendiente de devolución."
        raise ValidationError({"detail": msg})
    cantidad = cantidad or prestamo.cantidad
    if cantidad > prestamo.cantidad:
        raise ValidationError({"cantidad": f"Solo tiene {prestamo.cantidad}."})
    if cantidad < prestamo.cantidad:
        prestamo.cantidad -= cantidad
        prestamo.save(update_fields=["cantidad"])
        prestamo.pk, prestamo.cantidad = None, cantidad
        prestamo._state.adding = True  # noqa: SLF001
    prestamo.estado = estado
    prestamo.recibido_por = usuario
    prestamo.fecha_devolucion = timezone.now()
    prestamo.nota_devolucion = nota
    prestamo.save()
    if (
        estado == Prestamo.Estado.DANADO
        and reportar_falla
        and "mantenimiento" in encendidos()
    ):
        from mantenimiento.models import Solicitud

        material = prestamo.material
        Solicitud.objects.create(
            titulo=f"Daño en préstamo: {material.nombre}"[:120],
            lugar=material.taller,
            equipo=material.equipo,
            categoria=Solicitud.Categoria.LABORATORIO,
            detalle=nota or "Reportado al devolver material de laboratorio.",
            reportada_por=usuario,
        )
    return prestamo


@transaction.atomic
def resolver(prestamo: Prestamo, usuario, *, nota: str) -> Prestamo:
    """Cierra una incidencia de material dañado o extraviado."""
    prestamo = Prestamo.objects.select_for_update().get(pk=prestamo.pk)
    if prestamo.estado not in (Prestamo.Estado.DANADO, Prestamo.Estado.EXTRAVIADO):
        msg = "Solo se resuelven préstamos dañados o extraviados."
        raise ValidationError({"detail": msg})
    prestamo.estado = Prestamo.Estado.RESUELTO
    prestamo.recibido_por = usuario
    prestamo.nota_devolucion = f"{prestamo.nota_devolucion}\nResuelto: {nota}".strip()[
        :500
    ]
    prestamo.save(update_fields=["estado", "recibido_por", "nota_devolucion"])
    return prestamo


def adeudos_de_material(alumno: Alumno) -> list[str]:
    """Préstamos o incidencias abiertas del alumno (vacío si el módulo está apagado)."""
    if "laboratorios" not in encendidos():
        return []
    pendientes = Prestamo.objects.filter(
        alumno=alumno, estado__in=Prestamo.ABIERTOS
    ).select_related("material")
    return [
        f"{p.material.nombre} ({p.get_estado_display().lower()})" for p in pendientes
    ]
