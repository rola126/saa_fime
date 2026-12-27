"""Las materias de cada plan, los grupos de cada semestre y quién da cada materia."""

from datetime import date

from django.core.validators import RegexValidator
from django.db import models

from constancias.models import Empleado, PlanEstudios
from constancias.periodos import ULTIMO_MES_ENERO_JUNIO

PERIODO = r"^20\d{2}-[12]$"
HORAS_MAXIMAS = 20  # a la semana, de teoría o de práctica


def semestre_de(dia: date) -> str:
    """El semestre escolar de una fecha: «2027-1» (enero – junio) o «2027-2»."""
    return f"{dia.year}-{1 if dia.month <= ULTIMO_MES_ENERO_JUNIO else 2}"


def siguiente(periodo: str) -> str:
    """El semestre que va después."""
    anio, mitad = map(int, periodo.split("-"))
    return f"{anio}-2" if mitad == 1 else f"{anio + 1}-1"


def texto_de(periodo: str) -> str:
    """Como se lee: «Enero – junio 2027»."""
    anio, mitad = periodo.split("-")
    return f"{'Enero – junio' if mitad == '1' else 'Agosto – diciembre'} {anio}"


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

    class Meta:
        ordering = ["semestre", "clave"]
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "clave"], name="materia_unica_por_plan"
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

    periodo = models.CharField(max_length=6, validators=[RegexValidator(PERIODO)])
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
