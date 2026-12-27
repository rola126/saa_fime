"""Serializadores de protección de datos."""

from django.core.validators import URLValidator
from rest_framework import serializers

from constancias.models import Alumno

from .models import Aviso, Peticion


class AvisoSerializer(serializers.ModelSerializer):
    """El aviso, como lo lee cualquiera."""

    texto = serializers.CharField(max_length=6000)
    enlace = serializers.CharField(
        max_length=200,
        allow_blank=True,
        default="",
        validators=[URLValidator(schemes=["https"], message="Empieza con https://")],
    )

    class Meta:
        model = Aviso
        fields = ["texto", "enlace", "publicado"]
        read_only_fields = ["publicado"]


class PedirSerializer(serializers.Serializer):
    """Lo que pide el alumno en su página."""

    derecho = serializers.ChoiceField(choices=Peticion.Derecho)
    detalle = serializers.CharField(max_length=1000)


class AnotarSerializer(PedirSerializer):
    """La de quien la pide en persona: con su matrícula o, si no tiene, su nombre."""

    matricula = serializers.SlugRelatedField(
        slug_field="matricula",
        queryset=Alumno.objects.all(),
        source="alumno",
        required=False,
        error_messages={"does_not_exist": "No hay ningún alumno con esa matrícula."},
    )
    nombre = serializers.CharField(max_length=200, required=False)
    contacto = serializers.CharField(max_length=120)

    def validate(self, attrs):
        """Tiene que ser de alguien."""
        if not attrs.get("alumno") and not attrs.get("nombre"):
            msg = "Escribe su matrícula o su nombre."
            raise serializers.ValidationError({"nombre": msg})
        return attrs


class AtenderSerializer(serializers.Serializer):
    """Cómo terminó y qué se le contesta."""

    resultado = serializers.ChoiceField(choices=Peticion.Resultado)
    respuesta = serializers.CharField(max_length=1000)


class PeticionDeAlumnoSerializer(serializers.ModelSerializer):
    """Cómo va la suya."""

    derecho = serializers.CharField(source="get_derecho_display")
    resultado = serializers.CharField(source="get_resultado_display")

    class Meta:
        model = Peticion
        fields = [
            "id", "folio", "derecho", "detalle", "creada", "limite", "resultado",
            "respuesta",
        ]  # fmt: skip


class PeticionSerializer(PeticionDeAlumnoSerializer):
    """Para quien la atiende."""

    matricula = serializers.CharField(source="alumno.matricula", default="")
    registrada_por = serializers.CharField(
        source="registrada_por.username", default="", read_only=True
    )
    atendida_por = serializers.CharField(
        source="atendida_por.username", default="", read_only=True
    )

    class Meta(PeticionDeAlumnoSerializer.Meta):
        fields = [
            *PeticionDeAlumnoSerializer.Meta.fields,
            "matricula", "nombre", "contacto", "registrada_por", "atendida",
            "atendida_por",
        ]  # fmt: skip
