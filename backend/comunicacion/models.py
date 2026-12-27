"""Eventos del calendario interno y avisos oficiales segmentados."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from constancias.models import Carrera


class Publico(models.TextChoices):
    """A quién va dirigido un evento o aviso."""

    TODOS = "todos", "Todos"
    ALUMNOS = "alumnos", "Alumnos"
    PERSONAL = "personal", "Personal"
    DOCENTES = "docentes", "Docentes"


class EventoCalendario(models.Model):
    """Fecha o periodo relevante del calendario interno de la Facultad."""

    class Categoria(models.TextChoices):
        """Tipo de fecha; inhábiles y vacaciones pausan cómputos hábiles."""

        INHABIL = "inhabil", "Día inhábil"
        VACACIONES = "vacaciones", "Vacaciones"
        CUOTA = "cuota", "Plazo de cuota"
        EXAMEN = "examen", "Exámenes"
        ACADEMIA = "academia", "Academia"
        ACREDITACION = "acreditacion", "Acreditación"
        EVENTO = "evento", "Evento"

    titulo = models.CharField(max_length=160)
    categoria = models.CharField(max_length=14, choices=Categoria.choices)
    inicio = models.DateField()
    fin = models.DateField()
    descripcion = models.TextField(max_length=1000, blank=True)
    publico = models.CharField(
        max_length=10, choices=Publico.choices, default=Publico.TODOS
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["inicio", "id"]

    def __str__(self):
        return f"{self.titulo} ({self.inicio})"

    def clean(self):
        """La fecha de fin no puede ser anterior al inicio."""
        if self.inicio and self.fin and self.fin < self.inicio:
            raise ValidationError(
                {"fin": "La fecha final no puede ser anterior a la inicial."}
            )


class AvisoOficial(models.Model):
    """Comunicado oficial con vigencia y segmentación opcional."""

    class Prioridad(models.TextChoices):
        """Nivel de destaque en portada."""

        NORMAL = "normal", "Normal"
        IMPORTANTE = "importante", "Importante"

    titulo = models.CharField(max_length=160)
    cuerpo = models.TextField(max_length=3000)
    prioridad = models.CharField(
        max_length=12, choices=Prioridad.choices, default=Prioridad.NORMAL
    )
    desde = models.DateField()
    hasta = models.DateField()
    publico = models.CharField(
        max_length=10, choices=Publico.choices, default=Publico.TODOS
    )
    carrera = models.ForeignKey(
        Carrera,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="avisos",
    )
    semestre = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    activo = models.BooleanField(default=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["prioridad", "-desde", "-id"]

    def __str__(self):
        return self.titulo

    def clean(self):
        """La fecha final de vigencia no puede ir antes de la inicial."""
        if self.desde and self.hasta and self.hasta < self.desde:
            raise ValidationError(
                {"hasta": "La fecha final no puede ser anterior a la inicial."}
            )
