"""Fallas de las instalaciones y el seguimiento que se les da."""

from django.conf import settings
from django.db import models


class Solicitud(models.Model):
    """Una falla que alguien reportó."""

    class Categoria(models.TextChoices):
        """Quién la suele resolver depende de esto."""

        ELECTRICO = "electrico", "Eléctrico e iluminación"
        CLIMA = "clima", "Clima"
        AGUA = "agua", "Agua y drenaje"
        COMPUTO = "computo", "Cómputo y red"
        LABORATORIO = "laboratorio", "Equipo de laboratorio"
        MOBILIARIO = "mobiliario", "Mobiliario y edificio"
        LIMPIEZA = "limpieza", "Limpieza"
        OTRO = "otro", "Otro"

    class Estado(models.TextChoices):
        """En qué va."""

        NUEVA = "nueva", "Nueva"
        EN_PROCESO = "en_proceso", "En proceso"
        TERMINADA = "terminada", "Terminada"
        DESCARTADA = "descartada", "Descartada"

    ABIERTAS = (Estado.NUEVA, Estado.EN_PROCESO)

    titulo = models.CharField("qué falla", max_length=120)
    lugar = models.CharField(max_length=120)
    categoria = models.CharField(max_length=12, choices=Categoria.choices)
    urgente = models.BooleanField(default=False)
    detalle = models.TextField(max_length=2000, blank=True)
    # Texto libre: también la atienden proveedores, que no están en Empleados.
    responsable = models.CharField("quién la atiende", max_length=120, blank=True)
    estado = models.CharField(
        max_length=10, choices=Estado.choices, default=Estado.NUEVA
    )
    reportada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name_plural = "solicitudes"

    def __str__(self):
        return f"{self.folio} {self.titulo}"

    @property
    def folio(self) -> str:
        """Número con el que se le nombra: ``M-0001``."""
        return f"M-{self.pk:04d}"


class Avance(models.Model):
    """Un paso del seguimiento: quién la movió, a qué estado y qué anotó."""

    solicitud = models.ForeignKey(
        Solicitud, on_delete=models.CASCADE, related_name="avances"
    )
    estado = models.CharField(max_length=10, choices=Solicitud.Estado.choices)
    responsable = models.CharField(max_length=120, blank=True)
    nota = models.TextField(max_length=2000, blank=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["fecha", "id"]

    def __str__(self):
        return f"{self.solicitud_id}: {self.estado}"
