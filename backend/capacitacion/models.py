"""Registros de capacitación, certificaciones y constancias del personal."""

from django.conf import settings
from django.db import models
from django.db.models import Case, Value, When

from constancias.models import Empleado


class RegistroCapacitacionQuerySet(models.QuerySet):
    """Evita cargar los bytes de las constancias en listados."""

    def sin_archivo(self):
        """Agrega ``con_constancia`` y pospone ``constancia_pdf``."""
        return self.defer("constancia_pdf").annotate(
            con_constancia=Case(
                When(constancia_pdf__isnull=True, then=Value(False)),
                default=Value(True),
                output_field=models.BooleanField(),
            )
        )


class RegistroCapacitacion(models.Model):
    """Curso, certificación, perfil o capacitación de seguridad de un empleado."""

    class Tipo(models.TextChoices):
        """Clasificación para acreditación y seguimiento."""

        CURSO = "curso", "Curso"
        CERTIFICACION = "certificacion", "Certificación"
        PRODEP = "prodep", "Perfil PRODEP"
        SNI = "sni", "SNI"
        DIPLOMADO = "diplomado", "Diplomado"
        SEGURIDAD = "seguridad", "Seguridad en talleres"
        OTRO = "otro", "Otro"

    empleado = models.ForeignKey(
        Empleado, on_delete=models.PROTECT, related_name="capacitaciones"
    )
    tipo = models.CharField(max_length=15, choices=Tipo.choices, default=Tipo.CURSO)
    nombre = models.CharField(max_length=200)
    institucion = models.CharField(max_length=200, blank=True)
    horas = models.PositiveSmallIntegerField(default=0)
    fecha = models.DateField()
    vence = models.DateField(null=True, blank=True)
    notas = models.CharField(max_length=500, blank=True)
    constancia_pdf = models.BinaryField(null=True, blank=True, editable=False)
    constancia_nombre = models.CharField(max_length=160, blank=True)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    creado = models.DateTimeField(auto_now_add=True)

    objects = RegistroCapacitacionQuerySet.as_manager()

    class Meta:
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"{self.empleado.nombre} — {self.nombre}"
