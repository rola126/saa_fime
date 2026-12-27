"""Casos de atención a alumnos (dudas, quejas y sugerencias) con seguimiento."""

from django.conf import settings
from django.db import models

from constancias.models import Alumno


class Caso(models.Model):
    """Solicitud de atención abierta por un alumno desde su página."""

    class Tipo(models.TextChoices):
        """Naturaleza del caso."""

        DUDA = "duda", "Duda"
        QUEJA = "queja", "Queja"
        SUGERENCIA = "sugerencia", "Sugerencia"

    class Categoria(models.TextChoices):
        """Tema para orientar a quién le corresponde responder."""

        TRAMITES = "tramites", "Trámites y constancias"
        PAGOS = "pagos", "Pagos y adeudos"
        HORARIOS = "horarios", "Materias y horarios"
        INFRAESTRUCTURA = "infraestructura", "Salones y talleres"
        BECAS = "becas", "Becas"
        OTRO = "otro", "Otro"

    class Estado(models.TextChoices):
        """Avance del caso."""

        ABIERTA = "abierta", "Abierta"
        EN_ATENCION = "en_atencion", "En atención"
        RESPONDIDA = "respondida", "Respondida"
        CERRADA = "cerrada", "Cerrada"

    POR_CONTESTAR = (Estado.ABIERTA, Estado.EN_ATENCION)
    ABIERTOS = (*POR_CONTESTAR, Estado.RESPONDIDA)

    alumno = models.ForeignKey(
        Alumno, on_delete=models.PROTECT, related_name="casos_atencion"
    )
    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.DUDA)
    categoria = models.CharField(
        max_length=16, choices=Categoria.choices, default=Categoria.OTRO
    )
    asunto = models.CharField(max_length=160)
    mensaje = models.TextField(max_length=2000)
    estado = models.CharField(
        max_length=14, choices=Estado.choices, default=Estado.ABIERTA
    )
    asignado_a = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    limite = models.DateField()
    creado = models.DateTimeField(auto_now_add=True)
    respondido = models.DateTimeField(null=True, blank=True)
    cerrado = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creado", "-id"]

    def __str__(self):
        return f"{self.folio} — {self.asunto}"

    @property
    def folio(self) -> str:
        """Número con el que se identifica el caso: ``AT-0001``."""
        return f"AT-{self.pk:04d}"


class RespuestaCaso(models.Model):
    """Mensaje dentro del hilo de seguimiento de un caso."""

    caso = models.ForeignKey(Caso, on_delete=models.CASCADE, related_name="respuestas")
    autor_personal = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    de_alumno = models.BooleanField(default=False)
    mensaje = models.TextField(max_length=2000)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["creado", "id"]

    def __str__(self):
        return f"Respuesta a {self.caso.folio}"
