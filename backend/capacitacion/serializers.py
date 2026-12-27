"""Serializadores del módulo de capacitación y certificaciones."""

import re
from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from constancias.padron import TAMANO_MAXIMO

from .models import RegistroCapacitacion

DIAS_ALERTA = 60


class RegistroCapacitacionSerializer(serializers.ModelSerializer):
    """Lectura y escritura de cursos y certificaciones."""

    empleado_nombre = serializers.CharField(source="empleado.nombre", read_only=True)
    empleado_expediente = serializers.CharField(
        source="empleado.expediente", read_only=True
    )
    con_constancia = serializers.BooleanField(read_only=True, default=False)
    vigencia = serializers.SerializerMethodField()
    registrado_por = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = RegistroCapacitacion
        fields = [
            "id",
            "empleado",
            "empleado_nombre",
            "empleado_expediente",
            "tipo",
            "nombre",
            "institucion",
            "horas",
            "fecha",
            "vence",
            "vigencia",
            "notas",
            "con_constancia",
            "constancia_nombre",
            "registrado_por",
            "creado",
        ]
        read_only_fields = [
            "constancia_nombre",
            "registrado_por",
            "creado",
        ]

    def get_vigencia(self, obj) -> str:
        """``sin_vencer``, ``vigente``, ``por_vencer`` o ``vencida``."""
        if not obj.vence:
            return "sin_vencer"
        hoy = timezone.localdate()
        if obj.vence < hoy:
            return "vencida"
        if obj.vence <= hoy + timedelta(days=DIAS_ALERTA):
            return "por_vencer"
        return "vigente"

    def validate(self, attrs):
        """La fecha de vencimiento no puede ser anterior a la obtención."""
        fecha = attrs.get("fecha", getattr(self.instance, "fecha", None))
        vence = attrs.get("vence", getattr(self.instance, "vence", None))
        if fecha and vence and vence < fecha:
            raise serializers.ValidationError(
                {"vence": "La fecha de vencimiento no puede ir antes de la fecha."}
            )
        return attrs


class ConstanciaPdfSerializer(serializers.Serializer):
    """Valida que la constancia subida sea un PDF de máximo 5 MB."""

    archivo = serializers.FileField()

    def validate_archivo(self, archivo) -> tuple[str, bytes]:
        """Comprueba tamaño y firma ``%PDF-``."""
        if archivo.size > TAMANO_MAXIMO:
            raise serializers.ValidationError("El PDF pesa más de 5 MB.")
        contenido = archivo.read()
        if not contenido.startswith(b"%PDF-"):
            raise serializers.ValidationError("Ese archivo no es un PDF.")
        crudo = (archivo.name or "constancia.pdf").split("/")[-1].split("\\")[-1]
        nombre = re.sub(r"[^A-Za-z0-9._-]+", "_", crudo).strip("._")[:160]
        return nombre or "constancia.pdf", contenido
