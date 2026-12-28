"""Serializadores del módulo de oficios y minutas."""

import re

from django.contrib.auth import get_user_model
from rest_framework import serializers

from constancias.models import Puesto

from .models import Acuerdo, Minuta, Oficio, SerieOficio

TAMANO_MAX_ACUSE = 10 * 1024 * 1024
User = get_user_model()


class SerieOficioSerializer(serializers.ModelSerializer):
    """Serie o prefijo institucional para oficios."""

    class Meta:
        model = SerieOficio
        fields = ["id", "prefijo", "nombre", "orden", "activa"]

    def validate_prefijo(self, valor: str) -> str:
        """Limpia espacios y valida que solo use letras, dígitos, guiones o diagonal."""
        limpio = valor.strip().upper().strip("/")
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9/_-]{1,28}", limpio):
            raise serializers.ValidationError(
                "Usa solo letras, números, «/», «-» o «_» (ej. FIME/DIR)."
            )
        return limpio


class OficioSerializer(serializers.ModelSerializer):
    """Lectura y escritura de oficios emitidos o recibidos."""

    serie_prefijo = serializers.CharField(source="serie.prefijo", read_only=True)
    serie_nombre = serializers.CharField(source="serie.nombre", read_only=True)
    con_acuse = serializers.BooleanField(read_only=True, default=False)
    turnado_a_nombre = serializers.SerializerMethodField()
    creado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = Oficio
        fields = [
            "id",
            "serie",
            "serie_prefijo",
            "serie_nombre",
            "tipo",
            "anio",
            "consecutivo",
            "folio",
            "folio_externo",
            "fecha",
            "destinatario",
            "cargo_destinatario",
            "dependencia",
            "asunto",
            "cuerpo",
            "con_copia",
            "firmante",
            "firmante_cargo",
            "firmante_nombre",
            "turnado_a",
            "turnado_a_nombre",
            "fecha_limite",
            "estado",
            "motivo_cancelacion",
            "fecha_envio",
            "con_acuse",
            "acuse_nombre",
            "creado_por_nombre",
            "creado",
            "actualizado",
        ]
        read_only_fields = [
            "anio",
            "consecutivo",
            "folio",
            "motivo_cancelacion",
            "acuse_nombre",
            "creado",
            "actualizado",
        ]

    def get_turnado_a_nombre(self, obj) -> str:
        """Usuario al que se turnó el oficio."""
        if not obj.turnado_a:
            return ""
        return obj.turnado_a.get_full_name() or obj.turnado_a.username

    def get_creado_por_nombre(self, obj) -> str:
        """Usuario que registró el oficio."""
        return obj.creado_por.get_username() if obj.creado_por else ""

    def validate_estado(self, valor: str) -> str:
        """No permite cancelar desde PATCH; se usa la acción cancelar con motivo."""
        if valor == Oficio.Estado.CANCELADO:
            raise serializers.ValidationError(
                "Usa la opción «Cancelar oficio» para indicar el motivo."
            )
        return valor

    def validate(self, attrs):
        """Completa snapshots del firmante si se elige un Puesto."""
        if "firmante" in attrs and attrs["firmante"] is not None:
            puesto = attrs["firmante"]
            if not attrs.get("firmante_cargo"):
                attrs["firmante_cargo"] = puesto.cargo
            if not attrs.get("firmante_nombre"):
                attrs["firmante_nombre"] = puesto.nombre
        return attrs


class CancelarOficioSerializer(serializers.Serializer):
    """Motivo obligatorio al cancelar un oficio."""

    motivo = serializers.CharField(max_length=1000)

    def validate_motivo(self, valor: str) -> str:
        """No acepta motivo vacío."""
        limpio = valor.strip()
        if not limpio:
            raise serializers.ValidationError("Escribe el motivo de cancelación.")
        return limpio


class AcusePdfSerializer(serializers.Serializer):
    """Valida el acuse o copia firmada en PDF (máximo 10 MB)."""

    archivo = serializers.FileField()

    def validate_archivo(self, archivo) -> tuple[str, bytes]:
        """Comprueba tamaño y encabezado ``%PDF-``."""
        if archivo.size > TAMANO_MAX_ACUSE:
            raise serializers.ValidationError("El PDF pesa más de 10 MB.")
        contenido = archivo.read()
        if not contenido.startswith(b"%PDF-"):
            raise serializers.ValidationError("Ese archivo no es un PDF.")
        crudo = (archivo.name or "acuse.pdf").split("/")[-1].split("\\")[-1]
        nombre = re.sub(r"[^A-Za-z0-9._-]+", "_", crudo).strip("._")[:160]
        return nombre or "acuse.pdf", contenido


class AcuerdoSerializer(serializers.ModelSerializer):
    """Acuerdo de una minuta de junta."""

    minuta_folio = serializers.CharField(source="minuta.folio", read_only=True)
    minuta_titulo = serializers.CharField(source="minuta.titulo", read_only=True)
    responsable_etiqueta = serializers.SerializerMethodField()
    vencido = serializers.BooleanField(read_only=True)

    class Meta:
        model = Acuerdo
        fields = [
            "id",
            "minuta",
            "minuta_folio",
            "minuta_titulo",
            "descripcion",
            "responsable",
            "responsable_nombre",
            "responsable_etiqueta",
            "fecha_limite",
            "estado",
            "vencido",
            "nota_avance",
            "cumplido_en",
            "creado",
            "actualizado",
        ]
        read_only_fields = ["cumplido_en", "creado", "actualizado"]

    def get_responsable_etiqueta(self, obj) -> str:
        """Nombre legible del responsable."""
        if obj.responsable_nombre:
            return obj.responsable_nombre
        if obj.responsable:
            return obj.responsable.get_full_name() or obj.responsable.username
        return ""

    def validate(self, attrs):
        """Rellena ``responsable_nombre`` cuando se asigna un usuario."""
        resp = attrs.get("responsable", getattr(self.instance, "responsable", None))
        nombre = attrs.get(
            "responsable_nombre",
            getattr(self.instance, "responsable_nombre", ""),
        )
        if resp and not nombre:
            attrs["responsable_nombre"] = resp.get_full_name() or resp.username
        return attrs


class AvanceAcuerdoSerializer(serializers.ModelSerializer):
    """Campos editables por el responsable asignado sin permiso de gestión."""

    class Meta:
        model = Acuerdo
        fields = ["estado", "nota_avance"]


class MinutaSerializer(serializers.ModelSerializer):
    """Listado y creación/edición de minutas."""

    acuerdos_total = serializers.IntegerField(read_only=True, default=0)
    acuerdos_pendientes = serializers.IntegerField(read_only=True, default=0)
    creada_por_nombre = serializers.SerializerMethodField()
    aprobada_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = Minuta
        fields = [
            "id",
            "anio",
            "consecutivo",
            "folio",
            "titulo",
            "tipo",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "lugar",
            "convoco",
            "asistentes",
            "orden_del_dia",
            "resumen",
            "estado",
            "acuerdos_total",
            "acuerdos_pendientes",
            "creada_por_nombre",
            "aprobada_por_nombre",
            "aprobada_en",
            "creada",
            "actualizada",
        ]
        read_only_fields = [
            "anio",
            "consecutivo",
            "folio",
            "estado",
            "aprobada_en",
            "creada",
            "actualizada",
        ]

    def get_creada_por_nombre(self, obj) -> str:
        """Usuario creador de la minuta."""
        return obj.creada_por.get_username() if obj.creada_por else ""

    def get_aprobada_por_nombre(self, obj) -> str:
        """Usuario que aprobó la minuta."""
        return obj.aprobada_por.get_username() if obj.aprobada_por else ""

    def validate(self, attrs):
        """Valida que hora de fin sea posterior a hora de inicio."""
        ini = attrs.get("hora_inicio", getattr(self.instance, "hora_inicio", None))
        fin = attrs.get("hora_fin", getattr(self.instance, "hora_fin", None))
        if ini and fin and fin <= ini:
            raise serializers.ValidationError(
                {"hora_fin": "La hora de fin debe ser posterior a la de inicio."}
            )
        return attrs


class MinutaDetalleSerializer(MinutaSerializer):
    """Minuta completa con sus acuerdos."""

    acuerdos = AcuerdoSerializer(many=True, read_only=True)

    class Meta(MinutaSerializer.Meta):
        fields = [*MinutaSerializer.Meta.fields, "acuerdos"]


class PuestoOpcionSerializer(serializers.ModelSerializer):
    """Puesto y firmante elegible al redactar un oficio."""

    class Meta:
        model = Puesto
        fields = ["id", "cargo", "nombre"]


class PersonaOpcionSerializer(serializers.ModelSerializer):
    """Usuario elegible para turnar oficios o asignar acuerdos."""

    nombre = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "nombre"]

    def get_nombre(self, obj) -> str:
        """Nombre completo o usuario."""
        return obj.get_full_name() or obj.username
