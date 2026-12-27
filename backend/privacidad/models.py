"""El aviso de privacidad, quién lo leyó y lo que pide cada quien sobre sus datos."""

from django.conf import settings
from django.db import models
from django.utils import timezone

from constancias.models import Alumno


class Aviso(models.Model):
    """Una versión del aviso; no se edita ni se borra: se publica otra."""

    texto = models.TextField()
    enlace = models.URLField(blank=True)  # el integral, el de la Universidad
    publicado = models.DateTimeField(default=timezone.now)
    publicado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"Aviso del {timezone.localdate(self.publicado):%d/%m/%Y}"


class Enterado(models.Model):
    """La prueba de que lo leyó: en su cuenta o, sin ella, con el código de su ficha."""

    aviso = models.ForeignKey(Aviso, on_delete=models.PROTECT, related_name="enterados")
    alumno = models.ForeignKey(
        Alumno, on_delete=models.PROTECT, null=True, related_name="+"
    )
    ficha = models.ForeignKey(
        "pagos.Ficha", on_delete=models.PROTECT, null=True, related_name="+"
    )
    fecha = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["aviso", "alumno"], name="enterado_alumno_una_vez"
            ),
            models.UniqueConstraint(
                fields=["aviso", "ficha"], name="enterado_ficha_una_vez"
            ),
            models.CheckConstraint(
                condition=models.Q(alumno=None) ^ models.Q(ficha=None),
                name="enterado_de_alguien",
            ),
        ]

    def __str__(self):
        return f"{self.alumno or self.ficha}: {self.aviso}"


class Peticion(models.Model):
    """Lo que alguien pide sobre sus datos (derechos ARCO), y qué se le contestó."""

    class Derecho(models.TextChoices):
        """Los cuatro de la ley."""

        ACCESO = "acceso", "Saber qué datos tienen de mí"
        RECTIFICACION = "rectificacion", "Corregir un dato"
        CANCELACION = "cancelacion", "Borrar mis datos"
        OPOSICION = "oposicion", "Que dejen de usarlos para algo"

    class Resultado(models.TextChoices):
        """Cómo terminó."""

        HECHA = "hecha", "Se hizo"
        NO_PROCEDE = "no_procede", "No procede"
        TURNADA = "turnada", "Se mandó a la Unidad de Transparencia"

    alumno = models.ForeignKey(
        Alumno, on_delete=models.PROTECT, null=True, related_name="+"
    )
    nombre = models.CharField(max_length=200)  # como estaba ese día
    contacto = models.CharField(max_length=120, blank=True)  # si la pidió en persona
    derecho = models.CharField(max_length=15, choices=Derecho)
    detalle = models.CharField(max_length=1000)
    creada = models.DateTimeField(default=timezone.now)
    limite = models.DateField()  # para contestarla
    registrada_por = models.ForeignKey(  # vacío, la pidió en su página
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    resultado = models.CharField(max_length=12, choices=Resultado, blank=True)
    respuesta = models.CharField(max_length=1000, blank=True)  # la lee quien la pidió
    atendida = models.DateTimeField(null=True)
    atendida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )

    class Meta:
        ordering = ["creada", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["alumno", "derecho"],
                condition=models.Q(resultado=""),
                name="peticion_pendiente_una_vez",
            )
        ]

    def __str__(self):
        return f"{self.folio} de {self.nombre}"

    @property
    def folio(self) -> str:
        """Con el que se busca."""
        return f"DP-{self.pk:04d}"
