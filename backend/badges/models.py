"""Modelos de insignias digitales verificables (Open Badges 3.0)."""

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

from constancias.models import formatear_codigo, nuevo_codigo

VALIDADOR_HEX = RegexValidator(
    regex=r"^#[0-9a-fA-F]{6}$",
    message="Usa un color hexadecimal de 6 dígitos (ej. #d9b44f).",
)


class InsigniaQuerySet(models.QuerySet):
    """Consultas frecuentes del catálogo de insignias."""

    def sin_imagen(self):
        """Evita cargar los bytes del PNG cuando solo se necesitan metadatos."""
        return self.defer("imagen_png")


class Insignia(models.Model):
    """Definición de un logro (Achievement) en Open Badges 3.0."""

    class Tipo(models.TextChoices):
        """Tipos de logro admitidos por la especificación OBv3."""

        BADGE = "Badge", "Insignia"
        MICROCREDENTIAL = "MicroCredential", "Microcredencial"
        CERTIFICATE = "Certificate", "Certificado"
        COMPETENCY = "Competency", "Competencia"
        LICENSE = "License", "Licencia"

    clave = models.SlugField(max_length=60, unique=True)
    nombre = models.CharField(max_length=160)
    tipo = models.CharField(max_length=30, choices=Tipo.choices, default=Tipo.BADGE)
    descripcion = models.TextField()
    criterios = models.TextField()
    etiquetas = models.CharField(
        max_length=300,
        blank=True,
        help_text="Separadas por comas (ej. Python, Programación, Backend).",
    )
    vigencia_dias = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Vacío = sin vencimiento.",
    )
    color_acento = models.CharField(
        max_length=7,
        default="#d9b44f",
        validators=[VALIDADOR_HEX],
    )
    imagen_png = models.BinaryField(null=True, blank=True)
    imagen_nombre = models.CharField(max_length=160, blank=True)
    actividad_ae = models.ForeignKey(
        "extracurriculares.ActividadAE",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="insignias",
    )
    activa = models.BooleanField(default=True)
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="insignias_creadas",
    )
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    objects = InsigniaQuerySet.as_manager()

    class Meta:
        ordering = ["-activa", "nombre", "id"]
        verbose_name = "insignia"
        verbose_name_plural = "insignias"

    def __str__(self):
        return f"{self.nombre} ({self.clave})"

    @property
    def lista_etiquetas(self) -> list[str]:
        """Habilidades o etiquetas limpias como lista."""
        return [e.strip() for e in self.etiquetas.split(",") if e.strip()]

    @property
    def con_imagen(self) -> bool:
        """Indica si tiene PNG personalizado subido."""
        return bool(self.imagen_nombre)


class Credencial(models.Model):
    """Credencial verificable (OpenBadgeCredential) emitida a una persona."""

    insignia = models.ForeignKey(
        Insignia,
        on_delete=models.PROTECT,
        related_name="credenciales",
    )
    codigo = models.CharField(
        max_length=16,
        unique=True,
        default=nuevo_codigo,
        editable=False,
    )
    alumno = models.ForeignKey(
        "constancias.Alumno",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="credenciales_badge",
    )
    empleado = models.ForeignKey(
        "constancias.Empleado",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="credenciales_badge",
    )
    receptor_nombre = models.CharField(max_length=200)
    receptor_correo = models.EmailField(blank=True)
    evidencia_url = models.URLField(max_length=400, blank=True)
    evidencia_nota = models.TextField(blank=True)
    emitida_en = models.DateTimeField(default=timezone.now)
    vence_en = models.DateTimeField(null=True, blank=True)
    revocada_en = models.DateTimeField(null=True, blank=True)
    motivo_revocacion = models.CharField(max_length=300, blank=True)
    revocada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="credenciales_revocadas",
    )
    emitida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="credenciales_emitidas",
    )
    sal_correo = models.CharField(max_length=32, blank=True, editable=False)
    credencial_json = models.JSONField(default=dict, blank=True)
    jwt_firmado = models.TextField(blank=True)

    class Meta:
        ordering = ["-emitida_en", "-id"]
        verbose_name = "credencial emitida"
        verbose_name_plural = "credenciales emitidas"

    def __str__(self):
        return f"{self.folio} · {self.insignia.nombre} — {self.receptor_nombre}"

    @property
    def folio(self) -> str:
        """Folio consecutivo legible."""
        return f"BG-{self.pk:04d}" if self.pk else "BG-0000"

    @property
    def codigo_formateado(self) -> str:
        """Código con guiones para lectura humana."""
        return formatear_codigo(self.codigo)

    @property
    def estado(self) -> str:
        """Estado actual: revocada, vencida o vigente."""
        if self.revocada_en is not None:
            return "revocada"
        if self.vence_en is not None and self.vence_en < timezone.now():
            return "vencida"
        return "vigente"

    @property
    def tipo_receptor(self) -> str:
        """Origen de la persona que recibe la insignia."""
        if self.alumno_id:
            return "alumno"
        if self.empleado_id:
            return "empleado"
        return "externo"
