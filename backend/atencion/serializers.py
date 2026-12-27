"""Serializadores del módulo Atención."""

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from constancias.models import permisos_de

from .models import Caso, RespuestaCaso


class RespuestaCasoSerializer(serializers.ModelSerializer):
    """Lectura de un mensaje dentro del caso."""

    autor = serializers.SerializerMethodField()

    class Meta:
        model = RespuestaCaso
        fields = ["id", "de_alumno", "autor", "mensaje", "creado"]

    def get_autor(self, obj) -> str:
        """Nombre del trabajador o del alumno."""
        if obj.de_alumno:
            return obj.caso.alumno.nombre
        if obj.autor_personal_id:
            return (
                obj.autor_personal.get_full_name() or obj.autor_personal.get_username()
            )
        return "Facultad"


class CasoSerializer(serializers.ModelSerializer):
    """Listado de casos de atención."""

    alumno_matricula = serializers.CharField(source="alumno.matricula", read_only=True)
    alumno_nombre = serializers.CharField(source="alumno.nombre", read_only=True)
    asignado_nombre = serializers.SerializerMethodField()
    vencido = serializers.SerializerMethodField()

    class Meta:
        model = Caso
        fields = [
            "id",
            "folio",
            "alumno_matricula",
            "alumno_nombre",
            "tipo",
            "categoria",
            "asunto",
            "mensaje",
            "estado",
            "asignado_a",
            "asignado_nombre",
            "limite",
            "vencido",
            "creado",
            "respondido",
            "cerrado",
        ]

    def get_asignado_nombre(self, obj) -> str:
        """Quién atiende el caso."""
        if not obj.asignado_a_id:
            return ""
        return obj.asignado_a.get_full_name() or obj.asignado_a.get_username()

    def get_vencido(self, obj) -> bool:
        """Si sigue sin primera respuesta/cierre y ya pasó la fecha límite."""
        return (
            obj.estado in (Caso.Estado.ABIERTA, Caso.Estado.EN_ATENCION)
            and obj.limite < timezone.localdate()
        )


class CasoDetalleSerializer(CasoSerializer):
    """Caso completo con el hilo de respuestas."""

    respuestas = RespuestaCasoSerializer(many=True, read_only=True)

    class Meta(CasoSerializer.Meta):
        fields = [*CasoSerializer.Meta.fields, "respuestas"]


class AtenderCasoSerializer(serializers.Serializer):
    """Asignación de responsable o cambio de estado."""

    asignado_a = serializers.IntegerField(required=False, allow_null=True)
    estado = serializers.ChoiceField(
        choices=[Caso.Estado.ABIERTA, Caso.Estado.EN_ATENCION], required=False
    )

    def validate_asignado_a(self, valor):
        """Solo usuarios activos que pueden atender casos."""
        if valor is None:
            return None
        usuario = get_user_model().objects.filter(pk=valor, is_active=True).first()
        if not usuario or not permisos_de(usuario).atiende_atencion:
            raise serializers.ValidationError("Ese usuario no atiende Atención.")
        return usuario


class MensajeSerializer(serializers.Serializer):
    """Texto de una respuesta o un mensaje nuevo."""

    mensaje = serializers.CharField(max_length=2000)


class NuevoCasoSerializer(serializers.Serializer):
    """Datos para que el alumno abra una duda, queja o sugerencia."""

    tipo = serializers.ChoiceField(choices=Caso.Tipo.choices, default=Caso.Tipo.DUDA)
    categoria = serializers.ChoiceField(
        choices=Caso.Categoria.choices, default=Caso.Categoria.OTRO
    )
    asunto = serializers.CharField(max_length=160)
    mensaje = serializers.CharField(max_length=2000)
