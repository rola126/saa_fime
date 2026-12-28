"""Las materias de cada plan, los grupos del semestre, quién las da, cuándo y dónde."""

from django.core.validators import (
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models
from django.db.models.functions import Upper

from constancias.models import Empleado, PlanEstudios
from constancias.periodos import SEMESTRE

HORAS_MAXIMAS = 20  # a la semana, de teoría o de práctica
# Cada hora de clase es de 50 minutos (lo dijo la persona).
# shortcut: van seguidas desde las 7:00, sin receso; si no, se cambia aquí y en `tramo`.
MINUTOS, ENTRADA, CLASES_AL_DIA = 50, 7 * 60, 17


class Materia(models.Model):
    """Una materia de un plan, con sus horas a la semana."""

    plan = models.ForeignKey(
        PlanEstudios, on_delete=models.PROTECT, related_name="materias"
    )
    clave = models.CharField(max_length=20)
    nombre = models.CharField(max_length=160)
    semestre = models.PositiveSmallIntegerField()
    horas_teoria = models.PositiveSmallIntegerField("horas de teoría (HT)", default=0)
    horas_practica = models.PositiveSmallIntegerField(
        "horas de práctica (HP)", default=0
    )
    optativa = models.BooleanField(default=False)
    # La comparten las que son la misma en otros planes: una de cada plan.
    equivalencia = models.UUIDField(null=True, db_index=True)
    # Una persona ya vio las que se llaman igual en otro plan y dijo si son la misma.
    revisada = models.BooleanField(default=False)

    class Meta:
        ordering = ["semestre", "clave"]
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "clave"], name="materia_unica_por_plan"
            ),
            models.UniqueConstraint(
                fields=["plan", "equivalencia"], name="una_equivalente_por_plan"
            ),
        ]

    def __str__(self):
        return f"{self.clave} {self.nombre}"

    @property
    def horas(self) -> int:
        """Las que se dan a la semana."""
        return self.horas_teoria + self.horas_practica


class Grupo(models.Model):
    """Un grupo de un semestre; las materias que lleva son sus clases."""

    periodo = models.CharField(max_length=6, validators=[RegexValidator(SEMESTRE)])
    plan = models.ForeignKey(PlanEstudios, on_delete=models.PROTECT, related_name="+")
    semestre = models.PositiveSmallIntegerField()
    nombre = models.CharField(max_length=20)

    class Meta:
        ordering = ["plan__carrera__nombre", "plan__clave", "semestre", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["periodo", "plan", "semestre", "nombre"],
                name="grupo_unico_por_semestre",
            ),
        ]

    def __str__(self):
        siglas = self.plan.carrera.siglas or self.plan.carrera.nombre
        return f"{siglas} {self.semestre}.º {self.nombre}"


class Clase(models.Model):
    """Una materia que lleva un grupo, y quién la da; vacío, nadie todavía."""

    grupo = models.ForeignKey(Grupo, on_delete=models.PROTECT, related_name="clases")
    materia = models.ForeignKey(
        Materia, on_delete=models.PROTECT, related_name="clases"
    )
    docente = models.ForeignKey(
        Empleado,
        on_delete=models.PROTECT,
        related_name="clases",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["materia__optativa", "materia__semestre", "materia__clave"]
        constraints = [
            models.UniqueConstraint(
                fields=["grupo", "materia"], name="un_docente_por_materia_y_grupo"
            ),
        ]

    def __str__(self):
        return f"{self.materia} en {self.grupo}"


class Salon(models.Model):
    """Dónde se da una clase. El que ya tuvo clases no se borra: se deja de usar."""

    class Tipo(models.TextChoices):
        """Los de su sistema de horarios."""

        AULA = "aula", "Aula"
        LABORATORIO = "laboratorio", "Laboratorio"
        COMPUTO = "computo", "Cómputo"

    nombre = models.CharField(max_length=60)
    tipo = models.CharField(max_length=12, choices=Tipo, default=Tipo.AULA)
    lugares = models.PositiveSmallIntegerField(null=True, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["tipo", "nombre"]
        constraints = [
            models.UniqueConstraint(Upper("nombre"), name="salon_una_sola_vez"),
        ]

    def __str__(self):
        return self.nombre


class Hora(models.Model):
    """Una hora de clase (50 minutos) a la semana; el salón puede ir después."""

    class Dia(models.IntegerChoices):
        """De lunes a sábado."""

        LUNES = 1, "Lunes"
        MARTES = 2, "Martes"
        MIERCOLES = 3, "Miércoles"
        JUEVES = 4, "Jueves"
        VIERNES = 5, "Viernes"
        SABADO = 6, "Sábado"

    clase = models.ForeignKey(Clase, on_delete=models.PROTECT, related_name="horas")
    dia = models.PositiveSmallIntegerField(choices=Dia)
    numero = models.PositiveSmallIntegerField(
        "qué clase del día es",
        validators=[MinValueValidator(1), MaxValueValidator(CLASES_AL_DIA)],
    )
    salon = models.ForeignKey(
        Salon, on_delete=models.PROTECT, related_name="horas", null=True, blank=True
    )

    class Meta:
        ordering = ["dia", "numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["clase", "dia", "numero"], name="una_vez_a_esa_hora"
            ),
        ]

    def __str__(self):
        return f"{self.clase}, {self.get_dia_display()} de {tramo(self.numero)}"


def tramo(numero: int) -> str:
    """De qué hora a qué hora es esa clase del día: «7:50 a 8:40»."""
    empieza = ENTRADA + (numero - 1) * MINUTOS
    return " a ".join(f"{m // 60}:{m % 60:02}" for m in (empieza, empieza + MINUTOS))
