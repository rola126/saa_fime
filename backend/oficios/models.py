"""Modelos de series, oficios emitidos/recibidos, minutas y acuerdos."""

from django.conf import settings
from django.db import models
from django.db.models import Case, Value, When
from django.utils import timezone

from constancias.models import Puesto


class SerieOficio(models.Model):
    """Serie o prefijo institucional para el consecutivo anual de oficios."""

    prefijo = models.CharField(max_length=30, unique=True)
    nombre = models.CharField(max_length=120)
    orden = models.PositiveSmallIntegerField(default=1)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["orden", "prefijo"]
        verbose_name = "serie de oficios"
        verbose_name_plural = "series de oficios"

    def __str__(self):
        return f"{self.prefijo} - {self.nombre}"


class OficioQuerySet(models.QuerySet):
    """Evita cargar los bytes del acuse PDF en listados."""

    def sin_acuse(self):
        """Agrega ``con_acuse`` y pospone ``acuse_pdf``."""
        return self.defer("acuse_pdf").annotate(
            con_acuse=Case(
                When(acuse_pdf__isnull=True, then=Value(False)),
                default=Value(True),
                output_field=models.BooleanField(),
            )
        )


class Oficio(models.Model):
    """Oficio emitido o recibido con folio consecutivo anual por serie."""

    class Tipo(models.TextChoices):
        """Sentido de la correspondencia."""

        EMITIDO = "emitido", "Emitido"
        RECIBIDO = "recibido", "Recibido"

    class Estado(models.TextChoices):
        """Situación del oficio."""

        BORRADOR = "borrador", "Borrador"
        EMITIDO = "emitido", "Emitido"
        ENVIADO = "enviado", "Enviado"
        RESPONDIDO = "respondido", "Respondido"
        CANCELADO = "cancelado", "Cancelado"

    serie = models.ForeignKey(
        SerieOficio, on_delete=models.PROTECT, related_name="oficios"
    )
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.EMITIDO)
    anio = models.PositiveSmallIntegerField(db_index=True)
    consecutivo = models.PositiveIntegerField()
    folio = models.CharField(max_length=60, unique=True)
    folio_externo = models.CharField(max_length=80, blank=True)
    fecha = models.DateField(default=timezone.localdate)
    destinatario = models.CharField(max_length=180)
    cargo_destinatario = models.CharField(max_length=180, blank=True)
    dependencia = models.CharField(max_length=200, blank=True)
    asunto = models.CharField(max_length=250)
    cuerpo = models.TextField(blank=True)
    con_copia = models.TextField(blank=True)
    firmante = models.ForeignKey(
        Puesto,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    firmante_cargo = models.CharField(max_length=200, blank=True)
    firmante_nombre = models.CharField(max_length=120, blank=True)
    turnado_a = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="oficios_turnados",
    )
    fecha_limite = models.DateField(null=True, blank=True)
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.EMITIDO, db_index=True
    )
    motivo_cancelacion = models.TextField(blank=True)
    fecha_envio = models.DateField(null=True, blank=True)
    acuse_pdf = models.BinaryField(null=True, blank=True, editable=False)
    acuse_nombre = models.CharField(max_length=160, blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    objects = OficioQuerySet.as_manager()

    class Meta:
        ordering = ["-fecha", "-anio", "-consecutivo", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=("serie", "anio", "consecutivo"), name="oficio_serie_anio_num"
            )
        ]
        verbose_name = "oficio"
        verbose_name_plural = "oficios"

    def __str__(self):
        return f"{self.folio} - {self.asunto}"


class Minuta(models.Model):
    """Minuta de reunión o junta con folio consecutivo anual y acuerdos."""

    class Tipo(models.TextChoices):
        """Clasificación de la reunión."""

        DIRECCION = "direccion", "Dirección"
        ACADEMIA = "academia", "Academia"
        CONSEJO = "consejo", "Consejo"
        ADMINISTRATIVA = "administrativa", "Administrativa"
        OTRA = "otra", "Otra"

    class Estado(models.TextChoices):
        """Estado de la minuta."""

        BORRADOR = "borrador", "Borrador"
        APROBADA = "aprobada", "Aprobada"
        CANCELADA = "cancelada", "Cancelada"

    anio = models.PositiveSmallIntegerField(db_index=True)
    consecutivo = models.PositiveIntegerField()
    folio = models.CharField(max_length=40, unique=True)
    titulo = models.CharField(max_length=200)
    tipo = models.CharField(max_length=16, choices=Tipo.choices, default=Tipo.DIRECCION)
    fecha = models.DateField(default=timezone.localdate)
    hora_inicio = models.TimeField(null=True, blank=True)
    hora_fin = models.TimeField(null=True, blank=True)
    lugar = models.CharField(max_length=200, blank=True)
    convoco = models.CharField(max_length=180, blank=True)
    asistentes = models.TextField(blank=True)
    orden_del_dia = models.TextField(blank=True)
    resumen = models.TextField(blank=True)
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.BORRADOR, db_index=True
    )
    aprobada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    aprobada_en = models.DateTimeField(null=True, blank=True)
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-fecha", "-anio", "-consecutivo", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=("anio", "consecutivo"), name="minuta_anio_num"
            )
        ]
        verbose_name = "minuta"
        verbose_name_plural = "minutas"

    def __str__(self):
        return f"{self.folio} - {self.titulo}"


class Acuerdo(models.Model):
    """Acuerdo o compromiso derivado de una minuta de junta."""

    class Estado(models.TextChoices):
        """Avance del acuerdo."""

        PENDIENTE = "pendiente", "Pendiente"
        EN_PROCESO = "en_proceso", "En proceso"
        CUMPLIDO = "cumplido", "Cumplido"
        CANCELADO = "cancelado", "Cancelado"

    ABIERTOS = (Estado.PENDIENTE, Estado.EN_PROCESO)

    minuta = models.ForeignKey(
        Minuta, on_delete=models.CASCADE, related_name="acuerdos"
    )
    descripcion = models.TextField()
    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acuerdos_asignados",
    )
    responsable_nombre = models.CharField(max_length=160, blank=True)
    fecha_limite = models.DateField(null=True, blank=True)
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True
    )
    nota_avance = models.TextField(blank=True)
    cumplido_en = models.DateTimeField(null=True, blank=True)
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fecha_limite", "-id"]
        verbose_name = "acuerdo"
        verbose_name_plural = "acuerdos"

    def __str__(self):
        return f"{self.minuta.folio}: {self.descripcion[:60]}"

    @property
    def vencido(self) -> bool:
        """True si sigue abierto y ya pasó su fecha límite."""
        return (
            self.estado in self.ABIERTOS
            and self.fecha_limite is not None
            and self.fecha_limite < timezone.localdate()
        )
