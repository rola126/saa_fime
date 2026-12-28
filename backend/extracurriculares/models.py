"""Modelos de actividades extracurriculares, sesiones, asistencias y liberación AE."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Case, Value, When

from constancias.models import Alumno, Carrera


class AreaAE(models.Model):
    """Área oficial de actividades extracurriculares con su tope de horas válidas."""

    clave = models.SlugField(max_length=40, unique=True)
    nombre = models.CharField(max_length=120, unique=True)
    descripcion = models.TextField(blank=True, default="")
    tope_horas = models.PositiveSmallIntegerField(default=40)
    orden = models.PositiveSmallIntegerField(default=1)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name = "área de actividades extracurriculares"
        verbose_name_plural = "áreas de actividades extracurriculares"

    def __str__(self):
        return f"{self.nombre} ({self.tope_horas} h)"


class ActividadAEQuerySet(models.QuerySet):
    """Evita cargar los bytes del programa PDF en listados."""

    def sin_programa(self):
        """Agrega ``con_programa`` y pospone ``programa_pdf``."""
        return self.defer("programa_pdf").annotate(
            con_programa=Case(
                When(programa_pdf__isnull=True, then=Value(False)),
                default=Value(True),
                output_field=models.BooleanField(),
            )
        )


class ActividadAE(models.Model):
    """Actividad extracurricular sujeta a aprobación y pase de lista."""

    class Modalidad(models.TextChoices):
        """Forma en que se imparte la actividad."""

        PRESENCIAL = "presencial", "Presencial"
        VIRTUAL = "virtual", "Virtual"
        HIBRIDA = "hibrida", "Híbrida"

    class Estado(models.TextChoices):
        """Flujo de aprobación de una actividad."""

        PENDIENTE = "pendiente", "Pendiente de aprobar"
        APROBADA = "aprobada", "Aprobada"
        RECHAZADA = "rechazada", "Rechazada"
        CANCELADA = "cancelada", "Cancelada"

    area = models.ForeignKey(
        AreaAE, on_delete=models.PROTECT, related_name="actividades"
    )
    nombre = models.CharField(max_length=180)
    descripcion = models.TextField(blank=True)
    periodo = models.CharField(max_length=10, db_index=True)
    horas_valor = models.DecimalField(max_digits=5, decimal_places=2)
    modalidad = models.CharField(
        max_length=12, choices=Modalidad.choices, default=Modalidad.PRESENCIAL
    )
    ubicacion = models.CharField(max_length=200, blank=True)
    link_virtual = models.URLField(max_length=300, blank=True)
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    fecha_limite_inscripcion = models.DateField(null=True, blank=True)
    cupo_maximo = models.PositiveSmallIntegerField(null=True, blank=True)
    requisitos = models.TextField(blank=True)
    costo = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    carreras = models.ManyToManyField(
        Carrera, blank=True, related_name="actividades_ae"
    )
    encargados = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="actividades_ae_encargado",
    )
    programa_pdf = models.BinaryField(null=True, blank=True, editable=False)
    programa_nombre = models.CharField(max_length=180, blank=True)
    estado = models.CharField(
        max_length=12,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        db_index=True,
    )
    motivo_rechazo = models.TextField(blank=True)
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="actividades_ae_creadas",
    )
    revisada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="actividades_ae_revisadas",
    )
    revisada_en = models.DateTimeField(null=True, blank=True)
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    objects = ActividadAEQuerySet.as_manager()

    class Meta:
        ordering = ["-fecha_inicio", "-id"]
        verbose_name = "actividad extracurricular"
        verbose_name_plural = "actividades extracurriculares"

    def __str__(self):
        return f"{self.nombre} ({self.periodo})"


class SesionAE(models.Model):
    """Sesión individual de una actividad para tomar asistencia."""

    actividad = models.ForeignKey(
        ActividadAE, on_delete=models.CASCADE, related_name="sesiones"
    )
    titulo = models.CharField(max_length=160)
    fecha = models.DateField()
    hora_inicio = models.TimeField(null=True, blank=True)
    hora_fin = models.TimeField(null=True, blank=True)
    horas_valor = models.DecimalField(max_digits=5, decimal_places=2)
    ubicacion = models.CharField(max_length=200, blank=True)
    orden = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["fecha", "orden", "id"]
        verbose_name = "sesión de actividad extracurricular"
        verbose_name_plural = "sesiones de actividades extracurriculares"

    def __str__(self):
        return f"{self.actividad.nombre} - {self.titulo}"


class InscripcionAE(models.Model):
    """Inscripción de un alumno a una actividad extracurricular."""

    class Estado(models.TextChoices):
        """Situación de la inscripción."""

        ACTIVA = "activa", "Activa"
        CANCELADA = "cancelada", "Cancelada"

    alumno = models.ForeignKey(
        Alumno, on_delete=models.PROTECT, related_name="inscripciones_ae"
    )
    actividad = models.ForeignKey(
        ActividadAE, on_delete=models.PROTECT, related_name="inscripciones"
    )
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.ACTIVA
    )
    inscrita_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    aviso_emitido = models.TextField(blank=True)
    inscrita_en = models.DateTimeField(auto_now_add=True)
    cancelada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["alumno__nombre", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=("alumno", "actividad"), name="ae_inscripcion_unica"
            )
        ]
        verbose_name = "inscripción extracurricular"
        verbose_name_plural = "inscripciones extracurriculares"

    def __str__(self):
        return f"{self.alumno.matricula} - {self.actividad.nombre}"


class AsistenciaAE(models.Model):
    """Registro de asistencia y horas acreditadas por alumno y sesión."""

    inscripcion = models.ForeignKey(
        InscripcionAE, on_delete=models.CASCADE, related_name="asistencias"
    )
    sesion = models.ForeignKey(
        SesionAE, on_delete=models.CASCADE, related_name="asistencias"
    )
    asistio = models.BooleanField(default=False)
    horas_acreditadas = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("0.00")
    )
    observacion = models.CharField(max_length=200, blank=True)
    registrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    registrada_en = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("inscripcion", "sesion"), name="ae_asistencia_unica"
            )
        ]
        verbose_name = "asistencia extracurricular"
        verbose_name_plural = "asistencias extracurriculares"

    def __str__(self):
        return f"{self.inscripcion.alumno.matricula} - {self.sesion.titulo}"


class LiberacionAE(models.Model):
    """Constancia de liberación de una materia AE1..AE6."""

    alumno = models.ForeignKey(
        Alumno, on_delete=models.PROTECT, related_name="liberaciones_ae"
    )
    nivel = models.PositiveSmallIntegerField()
    periodo = models.CharField(max_length=10, db_index=True)
    horas_acumuladas = models.DecimalField(max_digits=6, decimal_places=2)
    desglose_areas = models.JSONField(default=list, blank=True)
    liberada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    liberada_en = models.DateTimeField(auto_now_add=True)
    observaciones = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["-liberada_en", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=("alumno", "nivel"), name="ae_liberacion_unica"
            )
        ]
        verbose_name = "liberación AE"
        verbose_name_plural = "liberaciones AE"

    def __str__(self):
        return f"{self.folio} {self.alumno.matricula} {self.clave}"

    @property
    def clave(self) -> str:
        """Etiqueta del nivel liberado: AE1 a AE6."""
        return f"AE{self.nivel}"

    @property
    def folio(self) -> str:
        """Folio legible de la constancia de liberación."""
        return f"AE-{self.pk:04d}"
