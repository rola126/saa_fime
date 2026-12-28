"""Serializadores de Cursos y diplomados (personal, público y aula)."""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from badges.models import Insignia
from pagos.models import Concepto

from .models import (
    AvisoCurso,
    Curso,
    EntregaCurso,
    Evaluacion,
    InscripcionCurso,
    Leccion,
    MaterialLeccion,
    MensajeCurso,
    ModuloCurso,
    Pregunta,
    SesionCurso,
    validar_url_segura,
)
from .services import calcular_progreso, cupo_ocupado


def _validar_url_drf(valor: str) -> str:
    limpio = (valor or "").strip()
    try:
        validar_url_segura(limpio)
    except DjangoValidationError as err:
        raise serializers.ValidationError(err.messages) from err
    return limpio


class PreguntaAdminSerializer(serializers.ModelSerializer):
    """Pregunta completa para gestión interna (incluye índice correcto)."""

    class Meta:
        model = Pregunta
        fields = [
            "id",
            "evaluacion",
            "enunciado",
            "opciones",
            "correcta",
            "explicacion",
            "orden",
        ]
        read_only_fields = ["evaluacion"]

    def validate_opciones(self, valor):
        """Exige entre 2 y 6 opciones de texto no vacías."""
        if not isinstance(valor, list):
            raise serializers.ValidationError("Las opciones deben enviarse en lista.")
        limpias = [str(o).strip() for o in valor if str(o).strip()]
        if len(limpias) < 2 or len(limpias) > 6:  # noqa: PLR2004
            raise serializers.ValidationError("Escribe entre 2 y 6 opciones válidas.")
        return limpias

    def validate(self, attrs):
        """Verifica que el índice ``correcta`` esté dentro de ``opciones``."""
        opciones = attrs.get(
            "opciones", self.instance.opciones if self.instance else []
        )
        correcta = attrs.get("correcta", self.instance.correcta if self.instance else 0)
        if not (0 <= correcta < len(opciones)):
            raise serializers.ValidationError(
                {"correcta": "El índice de respuesta correcta está fuera de rango."}
            )
        return attrs


class PreguntaAlumnoSerializer(serializers.ModelSerializer):
    """Pregunta segura para estudiantes: jamás expone ``correcta``."""

    class Meta:
        model = Pregunta
        fields = ["id", "enunciado", "opciones", "orden"]


class MaterialLeccionSerializer(serializers.ModelSerializer):
    """Metadatos de un archivo adjunto de lección (sin bytes binarios)."""

    tipo_texto = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = MaterialLeccion
        fields = [
            "id",
            "leccion",
            "titulo",
            "nombre_archivo",
            "tipo",
            "tipo_texto",
            "mime",
            "tamano",
            "orden",
            "subido_en",
        ]
        read_only_fields = [
            "leccion",
            "nombre_archivo",
            "tipo",
            "tipo_texto",
            "mime",
            "tamano",
            "subido_en",
        ]


class LeccionAdminSerializer(serializers.ModelSerializer):
    """Lección para gestión interna."""

    con_pdf = serializers.BooleanField(read_only=True)
    materiales = MaterialLeccionSerializer(many=True, read_only=True)

    class Meta:
        model = Leccion
        fields = [
            "id",
            "modulo",
            "titulo",
            "contenido",
            "video_url",
            "enlace_url",
            "archivo_nombre",
            "con_pdf",
            "materiales",
            "duracion_min",
            "orden",
            "obligatoria",
        ]
        read_only_fields = ["modulo", "archivo_nombre", "con_pdf", "materiales"]

    def validate_video_url(self, valor):
        """Acepta solo http:// o https://."""
        return _validar_url_drf(valor)

    def validate_enlace_url(self, valor):
        """Acepta solo http:// o https://."""
        return _validar_url_drf(valor)


class ModuloAdminSerializer(serializers.ModelSerializer):
    """Módulo con sus lecciones para gestión interna."""

    lecciones = LeccionAdminSerializer(many=True, read_only=True)

    class Meta:
        model = ModuloCurso
        fields = ["id", "curso", "titulo", "descripcion", "orden", "lecciones"]
        read_only_fields = ["curso"]


class EvaluacionAdminSerializer(serializers.ModelSerializer):
    """Evaluación completa con sus preguntas para gestión interna."""

    preguntas = PreguntaAdminSerializer(many=True, read_only=True)

    class Meta:
        model = Evaluacion
        fields = [
            "id",
            "curso",
            "modulo",
            "titulo",
            "instrucciones",
            "calificacion_minima",
            "intentos_maximos",
            "activa",
            "orden",
            "preguntas",
        ]
        read_only_fields = ["curso"]


class CursoResumenSerializer(serializers.ModelSerializer):
    """Resumen de curso para listados internos."""

    tipo_texto = serializers.CharField(source="get_tipo_display", read_only=True)
    modalidad_texto = serializers.CharField(
        source="get_modalidad_display", read_only=True
    )
    es_gratuito = serializers.BooleanField(read_only=True)
    precio = serializers.SerializerMethodField()
    precio_alumno = serializers.SerializerMethodField()
    precio_externo = serializers.SerializerMethodField()
    concepto_nombre = serializers.CharField(
        source="concepto.nombre", read_only=True, default=""
    )
    concepto_externo_nombre = serializers.CharField(
        source="concepto_externo.nombre", read_only=True, default=""
    )
    insignia_nombre = serializers.CharField(
        source="insignia.nombre", read_only=True, default=""
    )
    inscritos = serializers.SerializerMethodField()
    modulos_total = serializers.SerializerMethodField()
    evaluaciones_total = serializers.SerializerMethodField()
    puede_editar = serializers.SerializerMethodField()

    class Meta:
        model = Curso
        fields = [
            "id",
            "clave",
            "titulo",
            "tipo",
            "tipo_texto",
            "modalidad",
            "modalidad_texto",
            "descripcion",
            "objetivos",
            "instructor_nombre",
            "instructor_usuario",
            "duracion_horas",
            "fecha_inicio",
            "fecha_fin",
            "cupo",
            "inscritos",
            "concepto",
            "concepto_nombre",
            "concepto_externo",
            "concepto_externo_nombre",
            "es_gratuito",
            "precio",
            "precio_alumno",
            "precio_externo",
            "insignia",
            "insignia_nombre",
            "requiere_proyecto",
            "instrucciones_proyecto",
            "requiere_asistencia",
            "asistencia_minima_pct",
            "publicado",
            "activo",
            "modulos_total",
            "evaluaciones_total",
            "puede_editar",
            "creado",
            "actualizado",
        ]
        read_only_fields = ["creado", "actualizado"]

    def get_precio(self, obj) -> str | None:
        """Devuelve precio de alumno formateado o None si es gratuito."""
        return f"{obj.precio:.2f}" if obj.precio is not None else None

    def get_precio_alumno(self, obj) -> str | None:
        """Precio vigente para alumnos/exalumnos."""
        return f"{obj.precio_alumno:.2f}" if obj.precio_alumno is not None else None

    def get_precio_externo(self, obj) -> str | None:
        """Precio vigente para externos."""
        return f"{obj.precio_externo:.2f}" if obj.precio_externo is not None else None

    def get_puede_editar(self, obj) -> bool:
        """True si quien consulta puede editar contenido y revisar este curso."""
        from .permissions import puede_editar_curso

        req = self.context.get("request")
        return bool(req and puede_editar_curso(req.user, obj))

    def get_inscritos(self, obj) -> int:
        """Cantidad de inscripciones no canceladas."""
        return cupo_ocupado(obj)

    def get_modulos_total(self, obj) -> int:
        """Total de módulos configurados."""
        return obj.modulos.count()

    def get_evaluaciones_total(self, obj) -> int:
        """Total de evaluaciones configuradas."""
        return obj.evaluaciones.count()

    def _validar_concepto_activo(self, valor: Concepto | None):
        if valor is not None and (not valor.activo or not valor.precio):
            raise serializers.ValidationError(
                "Elige un concepto de pago activo y con precio asignado."
            )
        return valor

    def validate_concepto(self, valor: Concepto | None):
        """Solo permite vincular conceptos activos con precio definido."""
        return self._validar_concepto_activo(valor)

    def validate_concepto_externo(self, valor: Concepto | None):
        """Solo permite vincular conceptos activos con precio definido."""
        return self._validar_concepto_activo(valor)

    def validate_insignia(self, valor: Insignia | None):
        """Solo permite vincular insignias activas."""
        if valor is not None and not valor.activa:
            raise serializers.ValidationError("Elige una insignia activa del catálogo.")
        return valor

    def validate(self, attrs):
        """Comprueba coherencia entre fecha de inicio y fin."""
        inicio = attrs.get(
            "fecha_inicio", self.instance.fecha_inicio if self.instance else None
        )
        fin = attrs.get("fecha_fin", self.instance.fecha_fin if self.instance else None)
        if inicio and fin and fin < inicio:
            raise serializers.ValidationError(
                {"fecha_fin": "La fecha de fin no puede ser anterior al inicio."}
            )
        return attrs


class CursoDetalleAdminSerializer(CursoResumenSerializer):
    """Curso completo con módulos, lecciones y evaluaciones para edición."""

    modulos = ModuloAdminSerializer(many=True, read_only=True)
    evaluaciones = EvaluacionAdminSerializer(many=True, read_only=True)

    class Meta(CursoResumenSerializer.Meta):
        fields = [*CursoResumenSerializer.Meta.fields, "modulos", "evaluaciones"]


class EntregaAdminSerializer(serializers.ModelSerializer):
    """Datos de la entrega de proyecto sin bytes binarios."""

    con_pdf = serializers.BooleanField(read_only=True)
    estado_texto = serializers.CharField(source="get_estado_display", read_only=True)

    class Meta:
        model = EntregaCurso
        fields = [
            "id",
            "url_entrega",
            "archivo_nombre",
            "con_pdf",
            "nota",
            "estado",
            "estado_texto",
            "retroalimentacion",
            "enviada_en",
            "revisada_en",
        ]


class InscripcionAdminSerializer(serializers.ModelSerializer):
    """Inscripción vista desde el panel de gestión."""

    folio = serializers.CharField(read_only=True)
    codigo_formateado = serializers.CharField(read_only=True)
    curso_titulo = serializers.CharField(source="curso.titulo", read_only=True)
    curso_clave = serializers.CharField(source="curso.clave", read_only=True)
    curso_tipo_texto = serializers.CharField(
        source="curso.get_tipo_display", read_only=True
    )
    participante_nombre = serializers.CharField(read_only=True)
    participante_correo = serializers.CharField(read_only=True)
    tipo_participante = serializers.CharField(read_only=True)
    matricula = serializers.CharField(
        source="alumno.matricula", read_only=True, default=""
    )
    estado_texto = serializers.CharField(source="get_estado_display", read_only=True)
    pago_cubierto = serializers.BooleanField(read_only=True)
    ficha_referencia = serializers.CharField(
        source="ficha.referencia", read_only=True, default=""
    )
    ficha_codigo = serializers.CharField(
        source="ficha.codigo", read_only=True, default=""
    )
    ficha_vencida = serializers.BooleanField(read_only=True)
    ficha_vence = serializers.DateTimeField(
        source="ficha.vence", read_only=True, default=None
    )
    badge_codigo = serializers.CharField(
        source="credencial_badge.codigo", read_only=True, default=""
    )
    curso_tiene_insignia = serializers.SerializerMethodField()
    puede_editar = serializers.SerializerMethodField()
    progreso = serializers.SerializerMethodField()
    entrega = serializers.SerializerMethodField()

    class Meta:
        model = InscripcionCurso
        fields = [
            "id",
            "folio",
            "codigo",
            "codigo_formateado",
            "curso",
            "curso_clave",
            "curso_titulo",
            "curso_tipo_texto",
            "curso_tiene_insignia",
            "puede_editar",
            "participante_nombre",
            "participante_correo",
            "tipo_participante",
            "matricula",
            "estado",
            "estado_texto",
            "pago_cubierto",
            "ficha_referencia",
            "ficha_codigo",
            "ficha_vencida",
            "ficha_vence",
            "asistencia_pct",
            "calificacion_final",
            "badge_codigo",
            "inscrita_en",
            "completada_en",
            "cancelada_en",
            "motivo_cancelacion",
            "progreso",
            "entrega",
        ]

    def get_curso_tiene_insignia(self, obj) -> bool:
        """Indica si el curso está ligado a una insignia activa."""
        return bool(obj.curso.insignia_id and obj.curso.insignia.activa)

    def get_puede_editar(self, obj) -> bool:
        """True si quien consulta puede revisar/calificar esta inscripción."""
        from .permissions import puede_editar_curso

        req = self.context.get("request")
        return bool(req and puede_editar_curso(req.user, obj.curso))

    def get_progreso(self, obj) -> dict:
        """Avance actual de requisitos del participante."""
        return calcular_progreso(obj)

    def get_entrega(self, obj) -> dict | None:
        """Entrega de proyecto si existe."""
        entrega = EntregaCurso.objects.sin_pdf().filter(inscripcion=obj).first()
        return EntregaAdminSerializer(entrega).data if entrega else None


class CursoPublicoSerializer(serializers.ModelSerializer):
    """Ficha pública del curso (sin material interno ni respuestas)."""

    tipo_texto = serializers.CharField(source="get_tipo_display", read_only=True)
    modalidad_texto = serializers.CharField(
        source="get_modalidad_display", read_only=True
    )
    es_gratuito = serializers.BooleanField(read_only=True)
    precio = serializers.SerializerMethodField()
    precio_alumno = serializers.SerializerMethodField()
    precio_externo = serializers.SerializerMethodField()
    inscritos = serializers.SerializerMethodField()
    cupo_disponible = serializers.SerializerMethodField()
    insignia_nombre = serializers.CharField(
        source="insignia.nombre", read_only=True, default=""
    )
    temario = serializers.SerializerMethodField()

    class Meta:
        model = Curso
        fields = [
            "id",
            "clave",
            "titulo",
            "tipo",
            "tipo_texto",
            "modalidad",
            "modalidad_texto",
            "descripcion",
            "objetivos",
            "instructor_nombre",
            "duracion_horas",
            "fecha_inicio",
            "fecha_fin",
            "cupo",
            "inscritos",
            "cupo_disponible",
            "es_gratuito",
            "precio",
            "precio_alumno",
            "precio_externo",
            "requiere_proyecto",
            "requiere_asistencia",
            "asistencia_minima_pct",
            "insignia_nombre",
            "temario",
        ]

    def get_precio(self, obj) -> str | None:
        """Precio en texto o None si es gratuito."""
        return f"{obj.precio:.2f}" if obj.precio is not None else None

    def get_precio_alumno(self, obj) -> str | None:
        """Precio para alumnos/exalumnos."""
        return f"{obj.precio_alumno:.2f}" if obj.precio_alumno is not None else None

    def get_precio_externo(self, obj) -> str | None:
        """Precio para participantes externos."""
        return f"{obj.precio_externo:.2f}" if obj.precio_externo is not None else None

    def get_inscritos(self, obj) -> int:
        """Total de inscripciones vigentes."""
        return cupo_ocupado(obj)

    def get_cupo_disponible(self, obj) -> int | None:
        """Lugares libres o None si no hay límite."""
        if obj.cupo is None:
            return None
        return max(0, obj.cupo - cupo_ocupado(obj))

    def get_temario(self, obj) -> list[dict]:
        """Solo títulos y duración del temario, sin contenido descargable."""
        return [
            {
                "id": m.id,
                "titulo": m.titulo,
                "orden": m.orden,
                "lecciones": [
                    {
                        "id": lec.id,
                        "titulo": lec.titulo,
                        "duracion_min": lec.duracion_min,
                        "obligatoria": lec.obligatoria,
                    }
                    for lec in m.lecciones.all()
                ],
            }
            for m in obj.modulos.all()
        ]


class RegistroExternoSerializer(serializers.Serializer):
    """Datos para crear una cuenta externa."""

    nombre = serializers.CharField(max_length=200)
    correo = serializers.EmailField(max_length=254)
    telefono = serializers.CharField(max_length=30, required=False, allow_blank=True)
    contrasena = serializers.CharField(max_length=128, write_only=True)


class EntrarExternoSerializer(serializers.Serializer):
    """Credenciales de acceso externo."""

    correo = serializers.EmailField(max_length=254)
    contrasena = serializers.CharField(max_length=128, write_only=True)


class RecuperarCodigoSerializer(serializers.Serializer):
    """Solicitud de código temporal de recuperación."""

    correo = serializers.EmailField(max_length=254)


class RestablecerContrasenaSerializer(serializers.Serializer):
    """Restablecimiento de contraseña con código temporal de 8 dígitos."""

    correo = serializers.EmailField(max_length=254)
    codigo = serializers.CharField(max_length=12)
    contrasena = serializers.CharField(max_length=128, write_only=True)


class CambiarContrasenaSerializer(serializers.Serializer):
    """Cambio de contraseña para un participante externo autenticado."""

    contrasena_actual = serializers.CharField(max_length=128, write_only=True)
    contrasena_nueva = serializers.CharField(max_length=128, write_only=True)


class DuplicarCursoSerializer(serializers.Serializer):
    """Parámetros opcionales al duplicar un curso."""

    clave = serializers.SlugField(max_length=60, required=False, allow_blank=True)
    titulo = serializers.CharField(max_length=180, required=False, allow_blank=True)


class InscribirCursoAdminSerializer(serializers.Serializer):
    """Alta manual de un alumno en un curso por matrícula."""

    curso = serializers.PrimaryKeyRelatedField(queryset=Curso.objects.all())
    matricula = serializers.CharField(max_length=20)


class InscribirCursoAulaSerializer(serializers.Serializer):
    """Auto-inscripción de un participante autenticado."""

    curso_clave = serializers.SlugField(max_length=60)


class AsistenciaSerializer(serializers.Serializer):
    """Actualización del porcentaje de asistencia."""

    asistencia_pct = serializers.IntegerField(min_value=0, max_value=100)


class RevisarEntregaSerializer(serializers.Serializer):
    """Dictamen de revisión sobre la entrega de un proyecto."""

    estado = serializers.ChoiceField(
        choices=[
            EntregaCurso.EstadoEntrega.APROBADA,
            EntregaCurso.EstadoEntrega.OBSERVACIONES,
        ]
    )
    retroalimentacion = serializers.CharField(
        max_length=2000, required=False, allow_blank=True
    )


class IntentarEvaluacionSerializer(serializers.Serializer):
    """Respuestas enviadas por el participante."""

    respuestas = serializers.DictField(child=serializers.IntegerField(min_value=0))


class AvisoCursoSerializer(serializers.ModelSerializer):
    """Aviso o comunicado publicado en un curso."""

    creado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = AvisoCurso
        fields = [
            "id",
            "curso",
            "titulo",
            "mensaje",
            "fijado",
            "creado_por_nombre",
            "creado",
        ]
        read_only_fields = ["curso", "creado_por_nombre", "creado"]

    def get_creado_por_nombre(self, obj) -> str:
        """Nombre visible del autor del aviso."""
        if not obj.creado_por_id:
            return ""
        completo = f"{obj.creado_por.first_name} {obj.creado_por.last_name}".strip()
        return completo or obj.creado_por.username


class MensajeCursoSerializer(serializers.ModelSerializer):
    """Mensaje del foro general o de una lección."""

    autor_nombre = serializers.CharField(read_only=True)
    es_instructor = serializers.BooleanField(read_only=True)
    leccion_titulo = serializers.CharField(
        source="leccion.titulo", read_only=True, default=""
    )
    es_mio = serializers.SerializerMethodField()

    class Meta:
        model = MensajeCurso
        fields = [
            "id",
            "curso",
            "leccion",
            "leccion_titulo",
            "autor_nombre",
            "es_instructor",
            "es_mio",
            "texto",
            "creado",
        ]
        read_only_fields = [
            "curso",
            "leccion_titulo",
            "autor_nombre",
            "es_instructor",
            "es_mio",
            "creado",
        ]

    def get_es_mio(self, obj) -> bool:
        """Indica si el mensaje pertenece al usuario o participante actual."""
        alumno = self.context.get("alumno")
        externa = self.context.get("externa")
        if alumno is not None:
            return obj.autor_alumno_id == alumno.id
        if externa is not None:
            return obj.autor_externo_id == externa.id
        req = self.context.get("request")
        if req and getattr(req.user, "is_authenticated", False):
            return obj.autor_usuario_id == req.user.id
        return False

    def validate_texto(self, valor: str) -> str:
        """Exige texto no vacío y máximo 1500 caracteres."""
        limpio = (valor or "").strip()
        if not limpio:
            raise serializers.ValidationError("Escribe tu duda o comentario.")
        if len(limpio) > 1500:  # noqa: PLR2004
            raise serializers.ValidationError(
                "El mensaje no debe rebasar 1500 caracteres."
            )
        return limpio


class CrearMensajeAulaSerializer(serializers.Serializer):
    """Datos enviados por alumno o externo al publicar una duda."""

    leccion = serializers.IntegerField(required=False, allow_null=True)
    texto = serializers.CharField(max_length=1500)

    def validate_texto(self, valor: str) -> str:
        """Elimina espacios innecesarios y rechaza mensajes vacíos."""
        limpio = (valor or "").strip()
        if not limpio:
            raise serializers.ValidationError("Escribe tu duda o comentario.")
        return limpio


class SesionCursoSerializer(serializers.ModelSerializer):
    """Sesión programada del curso con resumen de asistencia."""

    presentes_ids = serializers.SerializerMethodField()
    total_presentes = serializers.SerializerMethodField()

    class Meta:
        model = SesionCurso
        fields = [
            "id",
            "curso",
            "titulo",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "lugar_o_enlace",
            "orden",
            "presentes_ids",
            "total_presentes",
        ]
        read_only_fields = ["curso", "presentes_ids", "total_presentes"]

    def get_presentes_ids(self, obj) -> list[int]:
        """IDs de inscripciones marcadas como presentes en la sesión."""
        return [a.inscripcion_id for a in obj.asistencias.all() if a.presente]

    def get_total_presentes(self, obj) -> int:
        """Total de participantes presentes."""
        return sum(1 for a in obj.asistencias.all() if a.presente)

    def validate_lugar_o_enlace(self, valor: str) -> str:
        """Permite salón en texto plano o URL http(s), bloqueando esquemas inseguros."""
        limpio = (valor or "").strip()
        if not limpio:
            return ""
        bajo = limpio.lower()
        if bajo.startswith(("javascript:", "data:", "vbscript:")):
            raise serializers.ValidationError("El enlace proporcionado no es seguro.")
        if "://" in limpio:
            _validar_url_drf(limpio)
        return limpio

    def validate(self, attrs):
        """Comprueba que hora_fin no sea anterior a hora_inicio."""
        inicio = attrs.get(
            "hora_inicio", self.instance.hora_inicio if self.instance else None
        )
        fin = attrs.get("hora_fin", self.instance.hora_fin if self.instance else None)
        if inicio and fin and fin < inicio:
            raise serializers.ValidationError(
                {"hora_fin": "La hora de término no puede ser anterior al inicio."}
            )
        return attrs


class PasarListaSesionSerializer(serializers.Serializer):
    """Lista de IDs de inscripciones presentes en una sesión."""

    presentes = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=True
    )


class InscribirMasivoSerializer(serializers.Serializer):
    """Alta en lote de alumnos por lista de matrículas."""

    curso = serializers.PrimaryKeyRelatedField(queryset=Curso.objects.all())
    matriculas = serializers.CharField(max_length=10000)
