"""Serializadores del módulo de actividades extracurriculares."""

import re
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Sum
from rest_framework import serializers

from constancias.models import Carrera, permisos_de
from constancias.periodos import SEMESTRE, semestre_de

from .models import ActividadAE, AreaAE, InscripcionAE, LiberacionAE, SesionAE
from .services import MAX_LIBERACIONES_POR_SEMESTRE, periodo_actual

TAMANO_MAX_PROGRAMA = 10 * 1024 * 1024
User = get_user_model()


class AreaAESerializer(serializers.ModelSerializer):
    """Área oficial con tope de horas válidas."""

    class Meta:
        model = AreaAE
        fields = [
            "id",
            "clave",
            "nombre",
            "descripcion",
            "tope_horas",
            "orden",
            "activa",
        ]

    def validate_tope_horas(self, valor: int) -> int:
        """El tope de horas debe estar entre 1 y 240."""
        if valor < 1 or valor > 240:  # noqa: PLR2004
            raise serializers.ValidationError("El tope debe estar entre 1 y 240 horas.")
        return valor


class SesionAESerializer(serializers.ModelSerializer):
    """Sesión de una actividad extracurricular."""

    class Meta:
        model = SesionAE
        fields = [
            "id",
            "actividad",
            "titulo",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "horas_valor",
            "ubicacion",
            "orden",
        ]
        read_only_fields = ["actividad"]

    def validate_horas_valor(self, valor: Decimal) -> Decimal:
        """Una sesión debe valer más de 0 horas."""
        if valor <= Decimal("0"):
            raise serializers.ValidationError("Las horas de la sesión deben ser > 0.")
        return valor

    def validate(self, attrs):
        """Valida rango de horas y que la suma de sesiones no supere la actividad."""
        ini = attrs.get("hora_inicio", getattr(self.instance, "hora_inicio", None))
        fin = attrs.get("hora_fin", getattr(self.instance, "hora_fin", None))
        if ini and fin and fin <= ini:
            raise serializers.ValidationError(
                {"hora_fin": "La hora de fin debe ser posterior a la de inicio."}
            )
        actividad = self.context.get("actividad") or getattr(
            self.instance, "actividad", None
        )
        if actividad is not None:
            otras = SesionAE.objects.filter(actividad=actividad)
            if self.instance is not None:
                otras = otras.exclude(pk=self.instance.pk)
            suma_otras = otras.aggregate(total=Sum("horas_valor"))["total"] or Decimal(
                "0"
            )
            horas_nueva = attrs.get(
                "horas_valor", getattr(self.instance, "horas_valor", Decimal("0"))
            )
            if suma_otras + horas_nueva > actividad.horas_valor:
                disp = actividad.horas_valor - suma_otras
                raise serializers.ValidationError(
                    {
                        "horas_valor": (
                            f"La suma supera las {actividad.horas_valor} h "
                            f"(disponible: {max(disp, Decimal('0'))} h)."
                        )
                    }
                )
        return attrs


class InscripcionAESerializer(serializers.ModelSerializer):
    """Lectura de una inscripción con su alumno y horas acreditadas."""

    alumno_id = serializers.IntegerField(source="alumno.id", read_only=True)
    matricula = serializers.CharField(source="alumno.matricula", read_only=True)
    alumno_nombre = serializers.CharField(source="alumno.nombre", read_only=True)
    carrera = serializers.CharField(source="alumno.carrera", read_only=True)
    horas_acreditadas = serializers.SerializerMethodField()
    sesiones_asistidas = serializers.SerializerMethodField()

    class Meta:
        model = InscripcionAE
        fields = [
            "id",
            "alumno_id",
            "matricula",
            "alumno_nombre",
            "carrera",
            "estado",
            "aviso_emitido",
            "horas_acreditadas",
            "sesiones_asistidas",
            "inscrita_en",
            "cancelada_en",
        ]

    def get_horas_acreditadas(self, obj) -> float:
        """Suma de horas acreditadas con asistencia en esta inscripción."""
        total = sum(
            (a.horas_acreditadas for a in obj.asistencias.all() if a.asistio),
            Decimal("0"),
        )
        return round(float(total), 2)

    def get_sesiones_asistidas(self, obj) -> int:
        """Cantidad de sesiones con asistencia."""
        return sum(1 for a in obj.asistencias.all() if a.asistio)


class ActividadAESerializer(serializers.ModelSerializer):
    """Listado y creación/edición de actividades extracurriculares."""

    area_nombre = serializers.CharField(source="area.nombre", read_only=True)
    area_clave = serializers.CharField(source="area.clave", read_only=True)
    con_programa = serializers.BooleanField(read_only=True, default=False)
    inscritos_activos = serializers.IntegerField(read_only=True, default=0)
    creada_por_nombre = serializers.SerializerMethodField()
    revisada_por_nombre = serializers.SerializerMethodField()
    carreras_info = serializers.SerializerMethodField()
    encargados_info = serializers.SerializerMethodField()
    puede_editar = serializers.SerializerMethodField()
    puede_operar = serializers.SerializerMethodField()
    periodo = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = ActividadAE
        fields = [
            "id",
            "area",
            "area_clave",
            "area_nombre",
            "nombre",
            "descripcion",
            "periodo",
            "horas_valor",
            "modalidad",
            "ubicacion",
            "link_virtual",
            "fecha_inicio",
            "fecha_fin",
            "fecha_limite_inscripcion",
            "cupo_maximo",
            "requisitos",
            "costo",
            "carreras",
            "carreras_info",
            "encargados",
            "encargados_info",
            "con_programa",
            "programa_nombre",
            "estado",
            "motivo_rechazo",
            "inscritos_activos",
            "creada_por",
            "creada_por_nombre",
            "revisada_por",
            "revisada_por_nombre",
            "revisada_en",
            "puede_editar",
            "puede_operar",
            "creada",
            "actualizada",
        ]
        read_only_fields = [
            "programa_nombre",
            "estado",
            "motivo_rechazo",
            "creada_por",
            "revisada_por",
            "revisada_en",
            "creada",
            "actualizada",
        ]

    def get_creada_por_nombre(self, obj) -> str:
        """Nombre de usuario creador."""
        return obj.creada_por.get_username() if obj.creada_por else ""

    def get_revisada_por_nombre(self, obj) -> str:
        """Nombre de usuario que revisó la actividad."""
        return obj.revisada_por.get_username() if obj.revisada_por else ""

    def get_carreras_info(self, obj) -> list[dict]:
        """Lista compacta de carreras permitidas (vacía = todas)."""
        return [
            {"id": c.id, "nombre": c.nombre, "siglas": c.siglas}
            for c in obj.carreras.all()
        ]

    def get_encargados_info(self, obj) -> list[dict]:
        """Lista compacta de responsables asignados."""
        return [
            {
                "id": u.id,
                "username": u.username,
                "nombre": u.get_full_name() or u.username,
            }
            for u in obj.encargados.all()
        ]

    def _usuario(self):
        req = self.context.get("request")
        return req.user if req and req.user.is_authenticated else None

    def get_puede_editar(self, obj) -> bool:
        """True si el usuario puede editar los datos generales de la actividad."""
        usuario = self._usuario()
        if not usuario:
            return False
        perms = permisos_de(usuario)
        if perms.coordina_extracurriculares or perms.libera_extracurriculares:
            return True
        return obj.creada_por_id == usuario.id and obj.estado in (
            ActividadAE.Estado.PENDIENTE,
            ActividadAE.Estado.RECHAZADA,
        )

    def get_puede_operar(self, obj) -> bool:
        """True si puede gestionar programa, sesiones, inscritos y asistencia."""
        usuario = self._usuario()
        if not usuario:
            return False
        perms = permisos_de(usuario)
        if perms.coordina_extracurriculares or perms.libera_extracurriculares:
            return True
        if obj.creada_por_id == usuario.id:
            return True
        return any(u.id == usuario.id for u in obj.encargados.all())

    def validate_link_virtual(self, valor: str) -> str:
        """Solo enlaces http/https para evitar esquemas peligrosos."""
        limpio = (valor or "").strip()
        if limpio and not limpio.startswith(("https://", "http://")):
            raise serializers.ValidationError("El enlace debe iniciar con https://.")
        return limpio

    def validate_cupo_maximo(self, valor):
        """El cupo, si se define, debe ser al menos 1."""
        if valor is not None and valor < 1:
            raise serializers.ValidationError("El cupo máximo debe ser al menos 1.")
        return valor

    def validate_costo(self, valor: Decimal) -> Decimal:
        """No se permiten costos negativos."""
        if valor < Decimal("0"):
            raise serializers.ValidationError("El costo no puede ser negativo.")
        return valor

    def validate(self, attrs):
        """Valida horas contra el tope del área, fechas y periodo semestral."""
        area = attrs.get("area", getattr(self.instance, "area", None))
        horas = attrs.get("horas_valor", getattr(self.instance, "horas_valor", None))
        if horas is not None:
            if horas <= Decimal("0") or horas > Decimal("40"):
                raise serializers.ValidationError(
                    {"horas_valor": "Las horas deben estar entre 1 y 40."}
                )
            if area is not None and horas > Decimal(area.tope_horas):
                raise serializers.ValidationError(
                    {
                        "horas_valor": (
                            f"No puede superar el tope de {area.tope_horas} h "
                            f"del área {area.nombre}."
                        )
                    }
                )
        inicio = attrs.get("fecha_inicio", getattr(self.instance, "fecha_inicio", None))
        fin = attrs.get("fecha_fin", getattr(self.instance, "fecha_fin", None))
        if inicio and fin and fin < inicio:
            raise serializers.ValidationError(
                {
                    "fecha_fin": (
                        "La fecha de fin no puede ir antes de la fecha de inicio."
                    )
                }
            )
        periodo = attrs.get("periodo")
        if (periodo is None and self.instance is None) or periodo == "":
            attrs["periodo"] = semestre_de(inicio) if inicio else periodo_actual()
        elif periodo is not None and not re.fullmatch(SEMESTRE, periodo.strip()):
            raise serializers.ValidationError(
                {"periodo": "Usa el formato YYYY-1 o YYYY-2 (ej. 2027-1)."}
            )
        elif periodo is not None:
            attrs["periodo"] = periodo.strip()
        return attrs


class ActividadAEDetalleSerializer(ActividadAESerializer):
    """Detalle completo con sesiones e inscripciones activas."""

    sesiones = SesionAESerializer(many=True, read_only=True)
    inscripciones = serializers.SerializerMethodField()

    class Meta(ActividadAESerializer.Meta):
        fields = [*ActividadAESerializer.Meta.fields, "sesiones", "inscripciones"]

    def get_inscripciones(self, obj) -> list[dict]:
        """Inscripciones activas ordenadas por alumno."""
        activas = [
            i
            for i in obj.inscripciones.all()
            if i.estado == InscripcionAE.Estado.ACTIVA
        ]
        return InscripcionAESerializer(activas, many=True).data


class ProgramaPdfSerializer(serializers.Serializer):
    """Valida que el programa de la actividad sea un PDF de máximo 10 MB."""

    archivo = serializers.FileField()

    def validate_archivo(self, archivo) -> tuple[str, bytes]:
        """Comprueba tamaño y firma ``%PDF-``."""
        if archivo.size > TAMANO_MAX_PROGRAMA:
            raise serializers.ValidationError("El PDF pesa más de 10 MB.")
        contenido = archivo.read()
        if not contenido.startswith(b"%PDF-"):
            raise serializers.ValidationError("Ese archivo no es un PDF.")
        crudo = (archivo.name or "programa.pdf").split("/")[-1].split("\\")[-1]
        nombre = re.sub(r"[^A-Za-z0-9._-]+", "_", crudo).strip("._")[:160]
        return nombre or "programa.pdf", contenido


class RechazoActividadSerializer(serializers.Serializer):
    """Motivo obligatorio para rechazar una actividad."""

    motivo = serializers.CharField(max_length=1000)

    def validate_motivo(self, valor: str) -> str:
        """No acepta motivo vacío."""
        limpio = valor.strip()
        if not limpio:
            raise serializers.ValidationError("Escribe el motivo del rechazo.")
        return limpio


class InscribirAlumnoSerializer(serializers.Serializer):
    """Inscripción hecha por personal indicando matrícula."""

    matricula = serializers.CharField(max_length=20)


class CancelarInscripcionSerializer(serializers.Serializer):
    """Cancela una inscripción por su identificador."""

    inscripcion = serializers.IntegerField(min_value=1)


class InscribirsePortalSerializer(serializers.Serializer):
    """Inscripción de un alumno desde su página."""

    actividad = serializers.IntegerField(min_value=1)


class RegistroAsistenciaInputSerializer(serializers.Serializer):
    """Renglón individual de pase de lista."""

    inscripcion = serializers.IntegerField(min_value=1)
    asistio = serializers.BooleanField()
    horas_acreditadas = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True
    )
    observacion = serializers.CharField(
        max_length=200, required=False, allow_blank=True
    )


class PaseListaSerializer(serializers.Serializer):
    """Lista completa de asistencia para una sesión."""

    sesion = serializers.IntegerField(min_value=1)
    registros = RegistroAsistenciaInputSerializer(many=True, allow_empty=False)


class LiberarLoteSerializer(serializers.Serializer):
    """Solicitud individual o masiva de liberación AE."""

    alumnos = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False
    )
    periodo = serializers.CharField(max_length=10)
    cantidad = serializers.IntegerField(
        min_value=1, max_value=MAX_LIBERACIONES_POR_SEMESTRE, default=1
    )
    observaciones = serializers.CharField(
        max_length=250, required=False, allow_blank=True, default=""
    )

    def validate_periodo(self, valor: str) -> str:
        """Valida formato de semestre."""
        limpio = valor.strip()
        if not re.fullmatch(SEMESTRE, limpio):
            raise serializers.ValidationError("Usa el formato YYYY-1 o YYYY-2.")
        return limpio


class LiberacionAESerializer(serializers.ModelSerializer):
    """Lectura de una liberación AE1..AE6."""

    folio = serializers.CharField(read_only=True)
    clave = serializers.CharField(read_only=True)
    matricula = serializers.CharField(source="alumno.matricula", read_only=True)
    alumno_nombre = serializers.CharField(source="alumno.nombre", read_only=True)
    carrera = serializers.CharField(source="alumno.carrera", read_only=True)
    liberada_por_nombre = serializers.SerializerMethodField()
    horas_acumuladas = serializers.SerializerMethodField()

    class Meta:
        model = LiberacionAE
        fields = [
            "id",
            "folio",
            "clave",
            "nivel",
            "periodo",
            "alumno",
            "matricula",
            "alumno_nombre",
            "carrera",
            "horas_acumuladas",
            "desglose_areas",
            "liberada_por_nombre",
            "liberada_en",
            "observaciones",
        ]

    def get_liberada_por_nombre(self, obj) -> str:
        """Usuario que autorizó la liberación."""
        return obj.liberada_por.get_username() if obj.liberada_por else ""

    def get_horas_acumuladas(self, obj) -> float:
        """Horas válidas acumuladas al liberar."""
        return round(float(obj.horas_acumuladas), 2)


class CarreraOpcionSerializer(serializers.ModelSerializer):
    """Carrera para filtros y formulario."""

    class Meta:
        model = Carrera
        fields = ["id", "nombre", "siglas"]


class PersonaOpcionSerializer(serializers.ModelSerializer):
    """Usuario elegible como encargado de actividad."""

    nombre = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "nombre"]

    def get_nombre(self, obj) -> str:
        """Nombre completo o usuario."""
        return obj.get_full_name() or obj.username
