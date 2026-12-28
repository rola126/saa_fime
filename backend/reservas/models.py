"""Modelos de espacios/recursos reservables y solicitudes de reserva."""

from datetime import datetime

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Upper
from django.utils import timezone


class Recurso(models.Model):
    """Espacio físico (auditorio, sala, laboratorio) o equipo reservable."""

    class Tipo(models.TextChoices):
        """Categoría del recurso reservable."""

        ESPACIO = "espacio", "Espacio"
        EQUIPO = "equipo", "Equipo / recurso"

    nombre = models.CharField(max_length=120)
    tipo = models.CharField(
        max_length=10, choices=Tipo.choices, default=Tipo.ESPACIO, db_index=True
    )
    ubicacion = models.CharField(max_length=150, blank=True)
    capacidad = models.PositiveSmallIntegerField(null=True, blank=True)
    salon = models.ForeignKey(
        "horarios.Salon",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recursos_reserva",
    )
    equipo = models.ForeignKey(
        "mantenimiento.Equipo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recursos_reserva",
    )
    requiere_autorizacion = models.BooleanField(default=True)
    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    notas = models.CharField(max_length=300, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["tipo", "nombre", "id"]
        constraints = [
            models.UniqueConstraint(Upper("nombre"), name="recurso_reserva_unico"),
        ]
        verbose_name = "recurso reservable"
        verbose_name_plural = "recursos reservables"

    def __str__(self):
        return f"{self.nombre} ({self.get_tipo_display()})"


class Reserva(models.Model):
    """Apartado de un espacio o préstamo de un recurso en fecha y horario."""

    class Estado(models.TextChoices):
        """Ciclo de vida de la reserva."""

        PENDIENTE = "pendiente", "Pendiente"
        APROBADA = "aprobada", "Aprobada"
        EN_USO = "en_uso", "En uso"
        DEVUELTA = "devuelta", "Finalizada"
        RECHAZADA = "rechazada", "Rechazada"
        CANCELADA = "cancelada", "Cancelada"

    OCUPAN = (Estado.PENDIENTE, Estado.APROBADA, Estado.EN_USO)

    recurso = models.ForeignKey(
        Recurso, on_delete=models.PROTECT, related_name="reservas"
    )
    fecha = models.DateField(db_index=True)
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    motivo = models.CharField(max_length=200)
    solicitante = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reservas_solicitadas",
    )
    solicitante_nombre = models.CharField(max_length=160, blank=True)
    area = models.CharField(max_length=120, blank=True)
    asistentes = models.PositiveSmallIntegerField(null=True, blank=True)
    estado = models.CharField(
        max_length=12,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        db_index=True,
    )
    notas = models.TextField(blank=True)
    autorizada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    autorizada_en = models.DateTimeField(null=True, blank=True)
    motivo_rechazo = models.CharField(max_length=300, blank=True)
    entregada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    entregada_en = models.DateTimeField(null=True, blank=True)
    devuelta_a = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    devuelta_en = models.DateTimeField(null=True, blank=True)
    nota_devolucion = models.CharField(max_length=300, blank=True)
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fecha", "hora_inicio", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(hora_fin__gt=F("hora_inicio")),
                name="reserva_fin_despues_inicio",
            ),
        ]
        verbose_name = "reserva"
        verbose_name_plural = "reservas"

    def __str__(self):
        return f"RES-{self.pk or 0:04d} - {self.recurso.nombre}"

    @property
    def folio(self) -> str:
        """Folio legible de la reserva."""
        return f"RES-{self.pk:04d}"

    @property
    def retrasada(self) -> bool:
        """True si sigue en uso después de la hora de fin programada."""
        if self.estado != self.Estado.EN_USO:
            return False
        ahora = timezone.localtime().replace(tzinfo=None)
        return datetime.combine(self.fecha, self.hora_fin) < ahora

    @property
    def quien(self) -> str:
        """Nombre visible del solicitante o responsable del uso."""
        return (
            self.solicitante_nombre
            or self.solicitante.get_full_name()
            or self.solicitante.username
        )
