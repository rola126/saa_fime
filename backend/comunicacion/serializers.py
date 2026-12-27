"""Serializadores del calendario interno y avisos oficiales."""

from datetime import timedelta

from rest_framework import serializers

from .models import AvisoOficial, EventoCalendario, Publico


class EventoSerializer(serializers.ModelSerializer):
    """Fecha o periodo del calendario interno."""

    creado_por = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = EventoCalendario
        fields = [
            "id",
            "titulo",
            "categoria",
            "inicio",
            "fin",
            "descripcion",
            "publico",
            "creado_por",
            "creado",
        ]
        read_only_fields = ["creado_por", "creado"]

    def validate(self, attrs):
        """Exige que la fecha final no vaya antes de la inicial."""
        inicio = attrs.get("inicio", getattr(self.instance, "inicio", None))
        fin = attrs.get("fin", getattr(self.instance, "fin", None))
        if inicio and fin and fin < inicio:
            raise serializers.ValidationError(
                {"fin": "La fecha final no puede ser anterior a la inicial."}
            )
        # Un año mal escrito en unas vacaciones recorrería todos los plazos.
        if inicio and fin and fin - inicio > timedelta(days=366):
            raise serializers.ValidationError(
                {"fin": "Son más de un año. Revisa las fechas."}
            )
        return attrs


class AvisoOficialSerializer(serializers.ModelSerializer):
    """Comunicado oficial segmentado."""

    creado_por = serializers.StringRelatedField(read_only=True)
    carrera_nombre = serializers.CharField(
        source="carrera.nombre", read_only=True, default=""
    )

    class Meta:
        model = AvisoOficial
        fields = [
            "id",
            "titulo",
            "cuerpo",
            "prioridad",
            "desde",
            "hasta",
            "publico",
            "carrera",
            "carrera_nombre",
            "semestre",
            "activo",
            "creado_por",
            "creado",
        ]
        read_only_fields = ["creado_por", "creado"]

    def validate(self, attrs):
        """Exige que ``hasta`` no sea anterior a ``desde``."""
        desde = attrs.get("desde", getattr(self.instance, "desde", None))
        hasta = attrs.get("hasta", getattr(self.instance, "hasta", None))
        if desde and hasta and hasta < desde:
            raise serializers.ValidationError(
                {"hasta": "La fecha final no puede ser anterior a la inicial."}
            )
        publico = attrs.get("publico", getattr(self.instance, "publico", None))
        if publico in (Publico.PERSONAL, Publico.DOCENTES):
            attrs["carrera"] = attrs["semestre"] = None  # son de los alumnos
        return attrs
