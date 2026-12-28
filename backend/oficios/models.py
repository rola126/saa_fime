"""Modelos de series, oficios emitidos/recibidos, minutas y acuerdos."""

from django.conf import settings
from django.db import models
from django.db.models import Case, Q, Value, When
from django.utils import timezone

from constancias.models import Puesto, formatear_codigo


class SerieOficio(models.Model):
    """Serie o prefijo institucional para el consecutivo anual de oficios."""

    prefijo = models.CharField(max_length=30, unique=True)
    nombre = models.CharField(max_length=120)
    orden = models.PositiveSmallIntegerField(default=1)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["orden", "prefijo"]
        verbose_name = "serie de oficios"
        verbose_name_plural = "series de oficios"

    def __str__(self):
        return f"{self.prefijo} - {self.nombre}"


class OficioQuerySet(models.QuerySet):
    """Evita cargar los bytes del acuse PDF en listados."""

    def sin_acuse(self):
        """Agrega ``con_acuse`` y pospone ``acuse_pdf``."""
        return self.defer("acuse_pdf").annotate(
            con_acuse=Case(
                When(acuse_pdf__isnull=True, then=Value(False)),
                default=Value(True),
                output_field=models.BooleanField(),
            )
        )


class Oficio(models.Model):
    """Oficio emitido o recibido con folio consecutivo anual por serie."""

    class Tipo(models.TextChoices):
        """Sentido de la correspondencia."""

        EMITIDO = "emitido", "Emitido"
        RECIBIDO = "recibido", "Recibido"

    class Estado(models.TextChoices):
        """Situación del oficio."""

        BORRADOR = "borrador", "Borrador"
        EMITIDO = "emitido", "Emitido"
        ENVIADO = "enviado", "Enviado"
        RESPONDIDO = "respondido", "Respondido"
        CANCELADO = "cancelado", "Cancelado"

    serie = models.ForeignKey(
        SerieOficio, on_delete=models.PROTECT, related_name="oficios"
    )
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.EMITIDO)
    anio = models.PositiveSmallIntegerField(db_index=True)
    consecutivo = models.PositiveIntegerField(null=True, blank=True)
    folio = models.CharField(max_length=60, unique=True, null=True, blank=True)  # noqa: DJ001
    folio_externo = models.CharField(max_length=80, blank=True)
    fecha = models.DateField(default=timezone.localdate)
    lugar = models.CharField(max_length=120, blank=True)
    destinatario = models.CharField(max_length=180)
    cargo_destinatario = models.CharField(max_length=180, blank=True)
    dependencia = models.CharField(max_length=200, blank=True)
    asunto = models.CharField(max_length=250)
    cuerpo = models.TextField(blank=True)
    con_copia = models.TextField(blank=True)
    incluir_lema = models.BooleanField(default=True)
    con_validacion = models.BooleanField(default=False)
    codigo = models.CharField(  # noqa: DJ001
        max_length=12, unique=True, null=True, blank=True, editable=False
    )
    huella = models.CharField(max_length=64, blank=True, editable=False)
    huella_pdf = models.CharField(max_length=64, blank=True, editable=False)
    sello_hmac = models.CharField(max_length=64, blank=True, editable=False)
    emitido_en = models.DateTimeField(null=True, blank=True, editable=False)
    firmante = models.ForeignKey(
        Puesto,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    firmante_cargo = models.CharField(max_length=200, blank=True)
    firmante_nombre = models.CharField(max_length=120, blank=True)
    turnado_a = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="oficios_turnados",
    )
    fecha_limite = models.DateField(null=True, blank=True)
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.EMITIDO, db_index=True
    )
    motivo_cancelacion = models.TextField(blank=True)
    fecha_envio = models.DateField(null=True, blank=True)
    acuse_pdf = models.BinaryField(null=True, blank=True, editable=False)
    acuse_nombre = models.CharField(max_length=160, blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    objects = OficioQuerySet.as_manager()

    class Meta:
        ordering = ["-fecha", "-anio", "-consecutivo", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=("serie", "anio", "consecutivo"),
                condition=Q(consecutivo__isnull=False),
                name="oficio_serie_anio_num",
            )
        ]
        verbose_name = "oficio"
        verbose_name_plural = "oficios"

    def __str__(self):
        return f"{self.folio or f'Borrador #{self.pk}'} - {self.asunto}"

    @property
    def codigo_visible(self) -> str:
        """El código en grupos de cuatro: ``ABCD-EFGH-JKMN``."""
        return formatear_codigo(self.codigo) if self.codigo else ""


class OficioFirmante(models.Model):
    """Firmante individual de un oficio (permite 1, Vo. Bo. o comisiones)."""

    oficio = models.ForeignKey(
        Oficio, on_delete=models.CASCADE, related_name="firmantes"
    )
    orden = models.PositiveSmallIntegerField(default=1)
    encabezado = models.CharField(max_length=80, blank=True)
    puesto = models.ForeignKey(
        Puesto,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    nombre = models.CharField(max_length=140)
    cargo = models.CharField(max_length=200, blank=True)
    usar_firma_digital = models.BooleanField(default=False)
    firma_imagen = models.BinaryField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["orden", "id"]
        verbose_name = "firmante de oficio"
        verbose_name_plural = "firmantes de oficio"

    def __str__(self):
        return f"{self.orden}. {self.nombre}"


class ArchivoPdfOficio(models.Model):
    """PDF congelado al emitir un oficio con validación QR."""

    oficio = models.OneToOneField(
        Oficio,
        on_delete=models.CASCADE,
        related_name="archivo_pdf",
        editable=False,
    )
    contenido = models.BinaryField(editable=False)

    class Meta:
        verbose_name = "PDF congelado de oficio"
        verbose_name_plural = "PDFs congelados de oficios"

    def __str__(self):
        return f"PDF de oficio {self.oficio_id}"


class FirmaPuesto(models.Model):
    """Rúbrica digitalizada en PNG transparente asociada a un puesto."""

    puesto = models.OneToOneField(
        Puesto, on_delete=models.CASCADE, related_name="firma_digital"
    )
    imagen = models.BinaryField(editable=False)
    actualizado = models.DateTimeField(auto_now=True)
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = "firma digital de puesto"
        verbose_name_plural = "firmas digitales de puestos"

    def __str__(self):
        return f"Firma de {self.puesto}"


class PlantillaOficio(models.Model):
    """Machote reutilizable para redactar oficios frecuentes."""

    nombre = models.CharField(max_length=140, unique=True)
    descripcion = models.CharField(max_length=250, blank=True)
    serie = models.ForeignKey(
        SerieOficio,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    asunto = models.CharField(max_length=250, blank=True)
    destinatario = models.CharField(max_length=180, blank=True)
    cargo_destinatario = models.CharField(max_length=180, blank=True)
    dependencia = models.CharField(max_length=200, blank=True)
    cuerpo = models.TextField(blank=True)
    con_copia = models.TextField(blank=True)
    incluir_lema = models.BooleanField(default=True)
    con_validacion = models.BooleanField(default=False)
    firmantes_base = models.JSONField(default=list, blank=True)
    activa = models.BooleanField(default=True)
    orden = models.PositiveSmallIntegerField(default=1)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name = "plantilla de oficio"
        verbose_name_plural = "plantillas de oficios"

    def __str__(self):
        return self.nombre


class Minuta(models.Model):
    """Minuta de reunión o junta con folio consecutivo anual y acuerdos."""

    class Tipo(models.TextChoices):
        """Clasificación de la reunión."""

        DIRECCION = "direccion", "Dirección"
        ACADEMIA = "academia", "Academia"
        CONSEJO = "consejo", "Consejo"
        ADMINISTRATIVA = "administrativa", "Administrativa"
        OTRA = "otra", "Otra"

    class Estado(models.TextChoices):
        """Estado de la minuta: antes de la junta, convocada; después, en borrador."""

        CONVOCADA = "convocada", "Convocada"
        BORRADOR = "borrador", "Borrador"
        APROBADA = "aprobada", "Aprobada"
        CANCELADA = "cancelada", "Cancelada"

    anio = models.PositiveSmallIntegerField(db_index=True)
    consecutivo = models.PositiveIntegerField()
    folio = models.CharField(max_length=40, unique=True)
    titulo = models.CharField(max_length=200)
    tipo = models.CharField(max_length=16, choices=Tipo.choices, default=Tipo.DIRECCION)
    fecha = models.DateField(default=timezone.localdate)
    hora_inicio = models.TimeField(null=True, blank=True)
    hora_fin = models.TimeField(null=True, blank=True)
    lugar = models.CharField(max_length=200, blank=True)
    convoco = models.CharField(max_length=180, blank=True)
    asunto = models.CharField(max_length=300, blank=True)
    comentarios = models.TextField(blank=True)  # qué llevar o preparar
    continua_de = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    resumen = models.TextField(blank=True)
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.BORRADOR, db_index=True
    )
    aprobada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    aprobada_en = models.DateTimeField(null=True, blank=True)
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-fecha", "-anio", "-consecutivo", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=("anio", "consecutivo"), name="minuta_anio_num"
            )
        ]
        verbose_name = "minuta"
        verbose_name_plural = "minutas"

    def __str__(self):
        return f"{self.folio} - {self.titulo}"


class AsistenteMinuta(models.Model):
    """A quién se convocó, si dijo que va y si fue; de la lista o un invitado."""

    minuta = models.ForeignKey(
        Minuta, on_delete=models.CASCADE, related_name="asistentes"
    )
    empleado = models.ForeignKey(
        "constancias.Empleado",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    nombre = models.CharField(max_length=200)
    va = models.BooleanField(null=True)  # vacío: no ha contestado
    fue = models.BooleanField(default=False)

    class Meta:
        ordering = ["pk"]  # como los escribieron: suele ir primero quien preside
        constraints = [
            models.UniqueConstraint(
                fields=["minuta", "empleado"], name="una_vez_por_minuta"
            )
        ]

    def __str__(self):
        return self.nombre


class PuntoMinuta(models.Model):
    """Un punto del orden del día y lo que se dijo de él."""

    minuta = models.ForeignKey(Minuta, on_delete=models.CASCADE, related_name="puntos")
    orden = models.PositiveSmallIntegerField()
    titulo = models.TextField()
    desarrollo = models.TextField(blank=True)

    class Meta:
        ordering = ["orden", "pk"]

    def __str__(self):
        return self.titulo


class Acuerdo(models.Model):
    """Acuerdo o compromiso derivado de una minuta de junta."""

    class Estado(models.TextChoices):
        """Avance del acuerdo."""

        PENDIENTE = "pendiente", "Pendiente"
        EN_PROCESO = "en_proceso", "En proceso"
        CUMPLIDO = "cumplido", "Cumplido"
        CANCELADO = "cancelado", "Cancelado"

    ABIERTOS = (Estado.PENDIENTE, Estado.EN_PROCESO)

    minuta = models.ForeignKey(
        Minuta, on_delete=models.CASCADE, related_name="acuerdos"
    )
    punto = models.ForeignKey(
        PuntoMinuta,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acuerdos",
    )
    descripcion = models.TextField()
    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acuerdos_asignados",
    )
    responsable_nombre = models.CharField(max_length=160, blank=True)
    fecha_limite = models.DateField(null=True, blank=True)
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True
    )
    nota_avance = models.TextField(blank=True)
    cumplido_en = models.DateTimeField(null=True, blank=True)
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["fecha_limite", "-id"]
        verbose_name = "acuerdo"
        verbose_name_plural = "acuerdos"

    def __str__(self):
        return f"{self.minuta.folio}: {self.descripcion[:60]}"

    @property
    def vencido(self) -> bool:
        """True si sigue abierto y ya pasó su fecha límite."""
        return (
            self.estado in self.ABIERTOS
            and self.fecha_limite is not None
            and self.fecha_limite < timezone.localdate()
        )
