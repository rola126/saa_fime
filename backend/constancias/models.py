"""Modelos del dominio: tipos de documento, alumnos y documentos emitidos."""

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


class TipoDocumento(models.Model):
    """Plantilla de documento. El administrador puede crear nuevos tipos."""

    nombre = models.CharField(max_length=120, unique=True)
    cuerpo = models.TextField(
        help_text="Texto del documento. Variables: {nombre} {matricula} {carrera} "
        "{semestre} {periodo} {promedio} {fecha} {folio}"
    )
    costo = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "tipo de documento"
        verbose_name_plural = "tipos de documento"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Alumno(models.Model):
    """Alumno al que se le expiden documentos."""

    matricula = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=200)
    carrera = models.CharField(max_length=200)
    semestre = models.CharField(max_length=30, blank=True)
    promedio = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.matricula} - {self.nombre}"


class Documento(models.Model):
    """Documento emitido y firmado, con su control de pago."""

    class Pago(models.TextChoices):
        """Estados posibles del pago."""

        PAGADO = "pagado", "Pagado"
        PENDIENTE = "pendiente", "No pagado"
        BECA = "beca", "Beca"

    folio = models.CharField(max_length=30, unique=True, editable=False)
    tipo = models.ForeignKey(TipoDocumento, on_delete=models.PROTECT)
    alumno = models.ForeignKey(Alumno, on_delete=models.PROTECT)
    periodo = models.CharField(max_length=60, blank=True)
    # Instantánea de los datos al momento de emitir (no cambia si el alumno cambia).
    datos = models.JSONField(default=dict, editable=False)
    emitido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    fecha = models.DateTimeField(default=timezone.now, editable=False)

    estado_pago = models.CharField(
        max_length=10, choices=Pago.choices, default=Pago.PENDIENTE
    )
    monto = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    recibo = models.CharField("folio de recibo", max_length=60, blank=True)
    observaciones = models.TextField(blank=True)

    huella = models.CharField(max_length=64, editable=False)  # SHA-256
    sello = models.TextField(editable=False)  # firma Ed25519 (base64)
    cancelado = models.BooleanField(default=False)
    motivo_cancelacion = models.CharField(max_length=200, blank=True)
    sincronizado = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["-fecha"]

    def __str__(self):
        return self.folio

    @staticmethod
    def siguiente_folio():
        """Calcula el siguiente folio del año, p. ej. ``FIME-2026-000001``."""
        anio = timezone.now().year
        with transaction.atomic():
            n = (
                Documento.objects.select_for_update()
                .filter(folio__startswith=f"FIME-{anio}-")
                .count()
                + 1
            )
        return f"FIME-{anio}-{n:06d}"
