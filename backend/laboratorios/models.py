"""Catálogo de material de talleres y control de préstamos."""

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce, Upper
from django.utils import timezone

from constancias.models import Alumno, Empleado
from mantenimiento.models import Equipo


class MaterialQuerySet(models.QuerySet):
    """Existencias calculadas desde los préstamos abiertos."""

    def con_disponibles(self):
        """Agrega ``prestados`` y ``disponibles`` sin alterar el orden."""
        ocupados = (
            Prestamo.objects.filter(
                material=models.OuterRef("pk"),
                estado__in=Prestamo.ABIERTOS,
            )
            .order_by()
            .values("material")
            .annotate(suma=Sum("cantidad"))
            .values("suma")
        )
        return self.annotate(
            prestados=Coalesce(models.Subquery(ocupados), 0),
        ).order_by("taller", "nombre", "id")


class Material(models.Model):
    """Herramienta o kit que se presta en un taller o laboratorio."""

    nombre = models.CharField("qué es", max_length=120)
    taller = models.CharField("taller o laboratorio", max_length=120)
    codigo = models.CharField("código o etiqueta", max_length=60, blank=True)
    equipo = models.ForeignKey(
        Equipo,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="materiales_prestamo",
    )
    total = models.PositiveSmallIntegerField(
        "cuántos hay", default=1, validators=[MinValueValidator(1)]
    )
    notas = models.CharField(max_length=300, blank=True)
    activo = models.BooleanField(default=True)

    objects = MaterialQuerySet.as_manager()

    class Meta:
        ordering = ["taller", "nombre", "id"]
        constraints = [
            models.UniqueConstraint(
                Upper("codigo"),
                condition=~Q(codigo=""),
                name="codigo_material_lab_unico",
            ),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.taller})"


class Prestamo(models.Model):
    """Préstamo de herramienta a un alumno o empleado."""

    class Estado(models.TextChoices):
        """Situación del material prestado."""

        PRESTADO = "prestado", "En préstamo"
        DEVUELTO = "devuelto", "Devuelto"
        DANADO = "danado", "Dañado"
        EXTRAVIADO = "extraviado", "Extraviado"
        RESUELTO = "resuelto", "Resuelto"

    ABIERTOS = (Estado.PRESTADO, Estado.DANADO, Estado.EXTRAVIADO)

    material = models.ForeignKey(
        Material, on_delete=models.PROTECT, related_name="prestamos"
    )
    cantidad = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)]
    )
    alumno = models.ForeignKey(
        Alumno,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="prestamos_lab",
    )
    empleado = models.ForeignKey(
        Empleado,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="prestamos_lab",
    )
    fecha_prestamo = models.DateTimeField(default=timezone.now, editable=False)
    fecha_limite = models.DateField()
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.PRESTADO
    )
    prestado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    recibido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    fecha_devolucion = models.DateTimeField(null=True, blank=True)
    notas = models.CharField(max_length=500, blank=True)
    nota_devolucion = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-fecha_prestamo", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(alumno__isnull=False) & Q(empleado__isnull=True))
                | (Q(alumno__isnull=True) & Q(empleado__isnull=False)),
                name="prestamo_de_una_persona",
            ),
        ]

    def __str__(self):
        quien = self.alumno or self.empleado
        return f"{self.material} → {quien}"
