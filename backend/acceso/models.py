"""El segundo paso de cada usuario, los módulos encendidos y la bitácora."""

from django.conf import settings
from django.db import models
from django.utils.crypto import get_random_string


def nueva_semilla() -> str:
    """Al azar; la clave de la app sale de ella y de ``SECRET_KEY``."""
    return get_random_string(32)


class SegundoPaso(models.Model):
    """La app de códigos de un usuario."""

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="segundo_paso"
    )
    semilla = models.CharField(max_length=32, default=nueva_semilla, editable=False)
    # El periodo del último código aceptado: ninguno sirve dos veces. Vacío hasta que
    # la persona escribe el primero.
    ultimo = models.BigIntegerField(null=True, editable=False)

    class Meta:
        verbose_name = "app de códigos"
        verbose_name_plural = "apps de códigos"

    def __str__(self):
        return f"App de códigos de {self.usuario}"


class EstadoModulo(models.Model):
    """Si un módulo está encendido. Sin renglón, como viene en ``modulos.MODULOS``."""

    clave = models.CharField(max_length=30, primary_key=True)
    activo = models.BooleanField()

    class Meta:
        verbose_name = "estado de un módulo"
        verbose_name_plural = "estados de los módulos"

    def __str__(self):
        return f"{self.clave}: {'encendido' if self.activo else 'apagado'}"


class Evento(models.Model):
    """Un renglón de la bitácora. Nada en el sistema los edita ni los borra."""

    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    # Texto y no llave foránea: el rastro queda aunque la cuenta se elimine.
    usuario = models.CharField(max_length=150)
    ip = models.GenericIPAddressField("IP", null=True)
    accion = models.CharField("acción", max_length=80)
    objeto = models.CharField(max_length=200, blank=True)
    detalle = models.CharField(max_length=500, blank=True)
    # Solo vio los datos de alguien; no cambió nada.
    consulta = models.BooleanField(default=False)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.usuario}: {self.accion} {self.objeto}".strip()
