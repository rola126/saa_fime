"""Serializadores de mantenimiento."""

from rest_framework import serializers

from .models import Avance, Solicitud


class _Persona(serializers.Field):
    """Nombre completo si lo hay; si no, el usuario."""

    def __init__(self, **kwargs):
        super().__init__(read_only=True, **kwargs)

    def to_representation(self, value) -> str:
        """El nombre que se muestra."""
        return value.get_full_name() or value.get_username()


class AvanceSerializer(serializers.ModelSerializer):
    """Un paso del seguimiento."""

    usuario = _Persona()

    class Meta:
        model = Avance
        fields = ["id", "estado", "responsable", "nota", "usuario", "fecha"]


class SolicitudSerializer(serializers.ModelSerializer):
    """Lo que se captura al reportar y lo que sale en la lista."""

    reportada_por = _Persona()

    class Meta:
        model = Solicitud
        fields = [
            "id", "folio", "titulo", "lugar", "categoria", "urgente", "detalle",
            "responsable", "estado", "reportada_por", "fecha",
        ]  # fmt: skip
        read_only_fields = ["responsable", "estado"]


class SolicitudDetalleSerializer(SolicitudSerializer):
    """La solicitud con su historial."""

    avances = AvanceSerializer(many=True, read_only=True)

    class Meta(SolicitudSerializer.Meta):
        fields = [*SolicitudSerializer.Meta.fields, "avances"]


class AtenderSerializer(serializers.ModelSerializer):
    """Lo que manda quien la atiende."""

    class Meta:
        model = Avance
        fields = ["estado", "responsable", "nota"]

    def validate(self, attrs):
        """Cerrarla exige decir qué se hizo o por qué se descarta."""
        if attrs["estado"] not in Solicitud.ABIERTAS and not attrs.get("nota"):
            raise serializers.ValidationError(
                {"nota": "Escribe qué se hizo o por qué se descarta."}
            )
        return attrs
