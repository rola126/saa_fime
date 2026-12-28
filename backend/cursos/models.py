"""Modelos del módulo Cursos y diplomados (LMS ligero)."""

import secrets
from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from constancias.models import formatear_codigo, nuevo_codigo

MAX_PDF = 5 * 1024 * 1024  # 5 MB (debajo del límite de 8 MB de Caddy)
MAX_MATERIAL = 5 * 1024 * 1024  # 5 MB por archivo de apoyo
MAX_MATERIALES_POR_LECCION = 15


def _nuevo_sello() -> str:
    """Sello aleatorio que invalida sesiones al cambiar la contraseña."""
    return secrets.token_hex(16)


def validar_url_segura(valor: str) -> None:
    """Permite únicamente URLs http:// o https:// con host válido."""
    limpio = (valor or "").strip()
    if not limpio:
        return
    partes = urlparse(limpio)
    if partes.scheme not in ("http", "https") or not partes.netloc:
        raise ValidationError(
            "La dirección debe empezar con http:// o https:// y tener un "
            "dominio válido."
        )


class CuentaExterna(models.Model):
    """Cuenta para personas externas que toman cursos sin matrícula institucional."""

    tercero = models.ForeignKey(
        "pagos.Tercero",
        on_delete=models.PROTECT,
        related_name="cuentas_cursos",
    )
    correo = models.EmailField(unique=True)
    nombre = models.CharField(max_length=200)
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    contrasena = models.CharField(max_length=128)
    sello = models.CharField(max_length=32, default=_nuevo_sello, editable=False)
    activa = models.BooleanField(default=True)
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre", "correo"]
        verbose_name = "cuenta externa de cursos"
        verbose_name_plural = "cuentas externas de cursos"

    def __str__(self):
        return f"{self.nombre} ({self.correo})"

    @property
    def is_authenticated(self) -> bool:
        """DRF exige este atributo en ``request.user``."""
        return True


class CodigoRecuperacionCurso(models.Model):
    """Código temporal de 8 dígitos para recuperar contraseña de una cuenta externa."""

    cuenta = models.OneToOneField(
        CuentaExterna, on_delete=models.CASCADE, related_name="codigo_recuperacion"
    )
    huella = models.CharField(max_length=64)
    vence = models.DateTimeField()
    intentos = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "código de recuperación de cursos"
        verbose_name_plural = "códigos de recuperación de cursos"

    def __str__(self):
        return f"Código para {self.cuenta.correo}"


class Curso(models.Model):
    """Curso, taller o diplomado ofertado por la Facultad."""

    class TipoCurso(models.TextChoices):
        """Tipo de oferta académica."""

        CURSO = "curso", "Curso"
        TALLER = "taller", "Taller"
        DIPLOMADO = "diplomado", "Diplomado"

    class ModalidadCurso(models.TextChoices):
        """Modalidad de impartición."""

        EN_LINEA = "en_linea", "En línea"
        PRESENCIAL = "presencial", "Presencial"
        HIBRIDO = "hibrido", "Híbrido"

    clave = models.SlugField(max_length=60, unique=True)
    titulo = models.CharField(max_length=180)
    tipo = models.CharField(
        max_length=20, choices=TipoCurso.choices, default=TipoCurso.CURSO
    )
    modalidad = models.CharField(
        max_length=20, choices=ModalidadCurso.choices, default=ModalidadCurso.EN_LINEA
    )
    descripcion = models.TextField(blank=True)
    objetivos = models.TextField(blank=True)
    instructor_nombre = models.CharField(max_length=180, blank=True)
    instructor_usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cursos_impartidos",
    )
    duracion_horas = models.PositiveSmallIntegerField(
        default=10, validators=[MinValueValidator(1), MaxValueValidator(1000)]
    )
    fecha_inicio = models.DateField(null=True, blank=True)
    fecha_fin = models.DateField(null=True, blank=True)
    cupo = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5000)],
        help_text="Vacío = sin límite de cupo.",
    )
    concepto = models.ForeignKey(
        "pagos.Concepto",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cursos",
        help_text="Vacío = gratuito para alumnos (y externos si no hay otra tarifa).",
    )
    concepto_externo = models.ForeignKey(
        "pagos.Concepto",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cursos_externos",
        help_text="Tarifa para externos; vacío usa el concepto general.",
    )
    insignia = models.ForeignKey(
        "badges.Insignia",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cursos",
    )
    requiere_proyecto = models.BooleanField(default=False)
    instrucciones_proyecto = models.TextField(blank=True)
    requiere_asistencia = models.BooleanField(default=False)
    asistencia_minima_pct = models.PositiveSmallIntegerField(
        default=80, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    publicado = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cursos_creados",
    )
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-publicado", "-creado", "titulo"]
        verbose_name = "curso o diplomado"
        verbose_name_plural = "cursos y diplomados"

    def __str__(self):
        return f"{self.titulo} ({self.clave})"

    def concepto_para(self, *, es_externo: bool):
        """Concepto vigente aplicable a alumno o participante externo."""
        if es_externo and self.concepto_externo_id is not None:
            if self.concepto_externo.activo and self.concepto_externo.precio:
                return self.concepto_externo
            return None
        if (
            self.concepto_id is not None
            and self.concepto.activo
            and self.concepto.precio
        ):
            return self.concepto
        return None

    @property
    def es_gratuito(self) -> bool:
        """Indica si el curso no tiene tarifa activa ni general ni para externos."""
        return (
            self.concepto_para(es_externo=False) is None
            and self.concepto_para(es_externo=True) is None
        )

    @property
    def precio(self):
        """Precio general vigente (alumnos) o None si es gratuito."""
        c = self.concepto_para(es_externo=False)
        return c.precio if c else None

    @property
    def precio_alumno(self):
        """Precio vigente para alumnos/exalumnos o None si es gratuito."""
        c = self.concepto_para(es_externo=False)
        return c.precio if c else None

    @property
    def precio_externo(self):
        """Precio vigente para externos o None si es gratuito."""
        c = self.concepto_para(es_externo=True)
        return c.precio if c else None


class ModuloCurso(models.Model):
    """Unidad o módulo ordenado dentro de un curso."""

    curso = models.ForeignKey(Curso, on_delete=models.CASCADE, related_name="modulos")
    titulo = models.CharField(max_length=180)
    descripcion = models.TextField(blank=True)
    orden = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["orden", "id"]
        verbose_name = "módulo de curso"
        verbose_name_plural = "módulos de curso"

    def __str__(self):
        return f"{self.orden}. {self.titulo} ({self.curso.clave})"


class LeccionQuerySet(models.QuerySet):
    """Consultas de lecciones evitando cargar PDFs en listados."""

    def sin_pdf(self):
        """Omite los bytes binarios del archivo PDF."""
        return self.defer("archivo_pdf")


class Leccion(models.Model):
    """Lección individual con texto, video/enlace externo y PDF opcional."""

    modulo = models.ForeignKey(
        ModuloCurso, on_delete=models.CASCADE, related_name="lecciones"
    )
    titulo = models.CharField(max_length=180)
    contenido = models.TextField(blank=True)
    video_url = models.URLField(
        max_length=500, blank=True, validators=[validar_url_segura]
    )
    enlace_url = models.URLField(
        max_length=500, blank=True, validators=[validar_url_segura]
    )
    archivo_pdf = models.BinaryField(null=True, blank=True, editable=False)
    archivo_nombre = models.CharField(max_length=180, blank=True)
    duracion_min = models.PositiveSmallIntegerField(
        default=15, validators=[MinValueValidator(1), MaxValueValidator(1440)]
    )
    orden = models.PositiveSmallIntegerField(default=1)
    obligatoria = models.BooleanField(default=True)

    objects = LeccionQuerySet.as_manager()

    class Meta:
        ordering = ["orden", "id"]
        verbose_name = "lección"
        verbose_name_plural = "lecciones"

    def __str__(self):
        return f"{self.orden}. {self.titulo}"

    @property
    def con_pdf(self) -> bool:
        """Indica si la lección tiene un archivo PDF adjunto."""
        return bool(self.archivo_nombre)


class MaterialLeccionQuerySet(models.QuerySet):
    """Consultas de materiales evitando cargar bytes binarios en listados."""

    def sin_contenido(self):
        """Omite el contenido binario del archivo."""
        return self.defer("contenido")


class MaterialLeccion(models.Model):
    """Archivo de apoyo (PDF, imagen, PPTX, DOCX, XLSX, ZIP, TXT/CSV) de una lección."""

    class TipoMaterial(models.TextChoices):
        """Categoría visual del archivo para el aula."""

        PDF = "pdf", "PDF"
        IMAGEN = "imagen", "Imagen"
        PRESENTACION = "presentacion", "Presentación"
        DOCUMENTO = "documento", "Documento"
        HOJA = "hoja", "Hoja de cálculo"
        ARCHIVO = "archivo", "Archivo"

    leccion = models.ForeignKey(
        Leccion, on_delete=models.CASCADE, related_name="materiales"
    )
    titulo = models.CharField(max_length=180, blank=True)
    nombre_archivo = models.CharField(max_length=180)
    tipo = models.CharField(max_length=20, choices=TipoMaterial.choices)
    mime = models.CharField(max_length=120)
    tamano = models.PositiveIntegerField(default=0)
    contenido = models.BinaryField(editable=False)
    orden = models.PositiveSmallIntegerField(default=1)
    subido_en = models.DateTimeField(auto_now_add=True)

    objects = MaterialLeccionQuerySet.as_manager()

    class Meta:
        ordering = ["orden", "id"]
        verbose_name = "material de lección"
        verbose_name_plural = "materiales de lección"

    def __str__(self):
        return f"{self.titulo or self.nombre_archivo} ({self.get_tipo_display()})"


class Evaluacion(models.Model):
    """Examen autocalificable de opción múltiple asociado a un curso o módulo."""

    curso = models.ForeignKey(
        Curso, on_delete=models.CASCADE, related_name="evaluaciones"
    )
    modulo = models.ForeignKey(
        ModuloCurso,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="evaluaciones",
    )
    titulo = models.CharField(max_length=180)
    instrucciones = models.TextField(blank=True)
    calificacion_minima = models.PositiveSmallIntegerField(
        default=70, validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    intentos_maximos = models.PositiveSmallIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(20)]
    )
    activa = models.BooleanField(default=True)
    orden = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["orden", "id"]
        verbose_name = "evaluación"
        verbose_name_plural = "evaluaciones"

    def __str__(self):
        return f"{self.titulo} ({self.curso.clave})"


class Pregunta(models.Model):
    """Pregunta de opción múltiple (la respuesta correcta jamás se envía al alumno)."""

    evaluacion = models.ForeignKey(
        Evaluacion, on_delete=models.CASCADE, related_name="preguntas"
    )
    enunciado = models.TextField()
    opciones = models.JSONField(default=list)
    correcta = models.PositiveSmallIntegerField(default=0)
    explicacion = models.TextField(blank=True)
    orden = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["orden", "id"]
        verbose_name = "pregunta"
        verbose_name_plural = "preguntas"

    def __str__(self):
        return f"{self.orden}. {self.enunciado[:60]}"


class InscripcionCurso(models.Model):
    """Inscripción de un alumno o participante externo en un curso."""

    class EstadoInscripcion(models.TextChoices):
        """Ciclo de vida de la inscripción."""

        PENDIENTE_PAGO = "pendiente_pago", "Pendiente de pago"
        ACTIVA = "activa", "Activa"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    curso = models.ForeignKey(
        Curso, on_delete=models.PROTECT, related_name="inscripciones"
    )
    alumno = models.ForeignKey(
        "constancias.Alumno",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inscripciones_cursos",
    )
    cuenta_externa = models.ForeignKey(
        CuentaExterna,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inscripciones",
    )
    ficha = models.ForeignKey(
        "pagos.Ficha",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inscripciones_cursos",
    )
    codigo = models.CharField(
        max_length=16, unique=True, default=nuevo_codigo, editable=False
    )
    estado = models.CharField(
        max_length=20,
        choices=EstadoInscripcion.choices,
        default=EstadoInscripcion.ACTIVA,
    )
    asistencia_pct = models.PositiveSmallIntegerField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    calificacion_final = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )
    credencial_badge = models.ForeignKey(
        "badges.Credencial",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inscripciones_cursos",
    )
    inscrita_en = models.DateTimeField(default=timezone.now)
    completada_en = models.DateTimeField(null=True, blank=True)
    cancelada_en = models.DateTimeField(null=True, blank=True)
    motivo_cancelacion = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-inscrita_en", "-id"]
        verbose_name = "inscripción a curso"
        verbose_name_plural = "inscripciones a cursos"
        constraints = [
            models.UniqueConstraint(
                fields=["curso", "alumno"],
                condition=Q(alumno__isnull=False) & ~Q(estado="cancelada"),
                name="curso_alumno_unico_activo",
            ),
            models.UniqueConstraint(
                fields=["curso", "cuenta_externa"],
                condition=Q(cuenta_externa__isnull=False) & ~Q(estado="cancelada"),
                name="curso_externo_unico_activo",
            ),
            models.CheckConstraint(
                condition=(
                    (Q(alumno__isnull=False) & Q(cuenta_externa__isnull=True))
                    | (Q(alumno__isnull=True) & Q(cuenta_externa__isnull=False))
                ),
                name="inscripcion_un_solo_participante",
            ),
        ]

    def __str__(self):
        return f"{self.folio} · {self.curso.clave} — {self.participante_nombre}"

    @property
    def folio(self) -> str:
        """Folio consecutivo legible."""
        return f"CUR-{self.pk:04d}" if self.pk else "CUR-0000"

    @property
    def codigo_formateado(self) -> str:
        """Código con guiones para lectura y verificación manual."""
        return formatear_codigo(self.codigo)

    @property
    def participante_nombre(self) -> str:
        """Nombre del alumno o participante externo."""
        if self.alumno_id:
            return self.alumno.nombre
        if self.cuenta_externa_id:
            return self.cuenta_externa.nombre
        return "Participante"

    @property
    def participante_correo(self) -> str:
        """Correo del participante."""
        if self.alumno_id:
            return self.alumno.correo or ""
        if self.cuenta_externa_id:
            return self.cuenta_externa.correo or ""
        return ""

    @property
    def tipo_participante(self) -> str:
        """Etiqueta de origen: alumno o externo."""
        return "alumno" if self.alumno_id else "externo"

    @property
    def pago_cubierto(self) -> bool:
        """Indica si la inscripción ya tiene acceso académico (gratis o pagada)."""
        if self.estado in (
            self.EstadoInscripcion.ACTIVA,
            self.EstadoInscripcion.COMPLETADA,
        ):
            return True
        if self.estado == self.EstadoInscripcion.CANCELADA:
            return False
        if self.ficha_id is None:
            return (
                self.curso.concepto_para(es_externo=bool(self.cuenta_externa_id))
                is None
            )
        return self.ficha.pago is not None

    @property
    def ficha_vencida(self) -> bool:
        """True si la ficha no se pagó ni se avisó y ya rebasó su vencimiento."""
        if (
            self.estado != self.EstadoInscripcion.PENDIENTE_PAGO
            or self.ficha_id is None
        ):
            return False
        return (
            self.ficha.pago is None
            and self.ficha.avisada is None
            and self.ficha.vence <= timezone.now()
        )


class AvanceLeccion(models.Model):
    """Registro de lección completada por un participante."""

    inscripcion = models.ForeignKey(
        InscripcionCurso, on_delete=models.CASCADE, related_name="avances"
    )
    leccion = models.ForeignKey(
        Leccion, on_delete=models.CASCADE, related_name="avances"
    )
    completada_en = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["inscripcion", "leccion"], name="avance_leccion_unico"
            )
        ]
        verbose_name = "avance de lección"
        verbose_name_plural = "avances de lecciones"

    def __str__(self):
        return f"{self.inscripcion_id} -> lección {self.leccion_id}"


class IntentoEvaluacion(models.Model):
    """Intento enviado y calificado en el servidor."""

    inscripcion = models.ForeignKey(
        InscripcionCurso, on_delete=models.CASCADE, related_name="intentos"
    )
    evaluacion = models.ForeignKey(
        Evaluacion, on_delete=models.CASCADE, related_name="intentos"
    )
    respuestas = models.JSONField(default=dict)
    aciertos = models.PositiveSmallIntegerField(default=0)
    total = models.PositiveSmallIntegerField(default=0)
    calificacion = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    aprobado = models.BooleanField(default=False)
    enviado_en = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-enviado_en", "-id"]
        verbose_name = "intento de evaluación"
        verbose_name_plural = "intentos de evaluación"

    def __str__(self):
        return (
            f"{self.inscripcion_id} · eval {self.evaluacion_id}: {self.calificacion}%"
        )


class EntregaQuerySet(models.QuerySet):
    """Consultas de entregas sin cargar los bytes del PDF."""

    def sin_pdf(self):
        """Omite el archivo PDF binario en listados."""
        return self.defer("archivo_pdf")


class EntregaCurso(models.Model):
    """Proyecto o entrega final evaluada por el instructor."""

    class EstadoEntrega(models.TextChoices):
        """Estado de revisión del proyecto."""

        ENVIADA = "enviada", "En revisión"
        APROBADA = "aprobada", "Aprobada"
        OBSERVACIONES = "observaciones", "Con observaciones"

    inscripcion = models.OneToOneField(
        InscripcionCurso, on_delete=models.CASCADE, related_name="entrega"
    )
    url_entrega = models.URLField(
        max_length=500, blank=True, validators=[validar_url_segura]
    )
    archivo_pdf = models.BinaryField(null=True, blank=True, editable=False)
    archivo_nombre = models.CharField(max_length=180, blank=True)
    nota = models.TextField(blank=True)
    estado = models.CharField(
        max_length=20,
        choices=EstadoEntrega.choices,
        default=EstadoEntrega.ENVIADA,
    )
    retroalimentacion = models.TextField(blank=True)
    revisada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="entregas_curso_revisadas",
    )
    revisada_en = models.DateTimeField(null=True, blank=True)
    enviada_en = models.DateTimeField(default=timezone.now)
    actualizada = models.DateTimeField(auto_now=True)

    objects = EntregaQuerySet.as_manager()

    class Meta:
        verbose_name = "entrega de curso"
        verbose_name_plural = "entregas de cursos"

    def __str__(self):
        return f"Entrega {self.inscripcion.folio} ({self.estado})"

    @property
    def con_pdf(self) -> bool:
        """Indica si la entrega incluye un archivo PDF adjunto."""
        return bool(self.archivo_nombre)


class AvisoCurso(models.Model):
    """Aviso o comunicado publicado por el instructor dentro de un curso."""

    curso = models.ForeignKey(Curso, on_delete=models.CASCADE, related_name="avisos")
    titulo = models.CharField(max_length=180)
    mensaje = models.TextField()
    fijado = models.BooleanField(default=False)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="avisos_curso_creados",
    )
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fijado", "-creado", "-id"]
        verbose_name = "aviso de curso"
        verbose_name_plural = "avisos de curso"

    def __str__(self):
        return f"{self.curso.clave}: {self.titulo}"


class MensajeCurso(models.Model):
    """Duda o respuesta publicada en el foro general o de una lección."""

    curso = models.ForeignKey(Curso, on_delete=models.CASCADE, related_name="mensajes")
    leccion = models.ForeignKey(
        Leccion,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="mensajes",
    )
    autor_usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mensajes_curso",
    )
    autor_alumno = models.ForeignKey(
        "constancias.Alumno",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="mensajes_curso",
    )
    autor_externo = models.ForeignKey(
        CuentaExterna,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="mensajes_curso",
    )
    texto = models.TextField()
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["creado", "id"]
        verbose_name = "mensaje de curso"
        verbose_name_plural = "mensajes de curso"
        constraints = [
            models.CheckConstraint(
                condition=(
                    (
                        Q(autor_usuario__isnull=False)
                        & Q(autor_alumno__isnull=True)
                        & Q(autor_externo__isnull=True)
                    )
                    | (
                        Q(autor_usuario__isnull=True)
                        & Q(autor_alumno__isnull=False)
                        & Q(autor_externo__isnull=True)
                    )
                    | (
                        Q(autor_usuario__isnull=True)
                        & Q(autor_alumno__isnull=True)
                        & Q(autor_externo__isnull=False)
                    )
                ),
                name="mensaje_curso_un_solo_autor",
            )
        ]

    def __str__(self):
        return f"{self.curso.clave} · {self.autor_nombre}: {self.texto[:40]}"

    @property
    def autor_nombre(self) -> str:
        """Nombre visible de quien publicó el mensaje."""
        if self.autor_usuario_id:
            completo = (
                f"{self.autor_usuario.first_name} {self.autor_usuario.last_name}"
            ).strip()
            return completo or self.autor_usuario.username
        if self.autor_alumno_id:
            return self.autor_alumno.nombre
        if self.autor_externo_id:
            return self.autor_externo.nombre
        return "Participante"

    @property
    def es_instructor(self) -> bool:
        """True si el mensaje fue escrito por personal o instructor."""
        return bool(self.autor_usuario_id)


class SesionCurso(models.Model):
    """Sesión programada (presencial o en vivo) para pase de lista."""

    curso = models.ForeignKey(Curso, on_delete=models.CASCADE, related_name="sesiones")
    titulo = models.CharField(max_length=180)
    fecha = models.DateField()
    hora_inicio = models.TimeField(null=True, blank=True)
    hora_fin = models.TimeField(null=True, blank=True)
    lugar_o_enlace = models.CharField(max_length=300, blank=True)
    orden = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["fecha", "orden", "id"]
        verbose_name = "sesión de curso"
        verbose_name_plural = "sesiones de curso"

    def __str__(self):
        return f"{self.curso.clave} · {self.fecha} — {self.titulo}"


class AsistenciaSesion(models.Model):
    """Registro individual de asistencia por sesión."""

    sesion = models.ForeignKey(
        SesionCurso, on_delete=models.CASCADE, related_name="asistencias"
    )
    inscripcion = models.ForeignKey(
        InscripcionCurso, on_delete=models.CASCADE, related_name="asistencias_sesion"
    )
    presente = models.BooleanField(default=True)
    registrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="asistencias_curso_registradas",
    )
    registrada_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "asistencia de sesión"
        verbose_name_plural = "asistencias de sesiones"
        constraints = [
            models.UniqueConstraint(
                fields=["sesion", "inscripcion"], name="asistencia_sesion_unica"
            )
        ]

    def __str__(self):
        marca = "Presente" if self.presente else "Ausente"
        return f"{self.sesion_id} · {self.inscripcion_id} ({marca})"
