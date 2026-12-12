"""Serializadores de la API."""

from rest_framework import serializers

from . import services
from .models import Alumno, Documento, TipoDocumento


class TipoDocumentoSerializer(serializers.ModelSerializer):
    """Tipo de documento disponible para emitir."""

    class Meta:
        model = TipoDocumento
        fields = ["id", "nombre", "costo"]


class AlumnoSerializer(serializers.ModelSerializer):
    """Datos del alumno."""

    class Meta:
        model = Alumno
        fields = ["matricula", "nombre", "carrera", "semestre", "promedio"]
        extra_kwargs = {"matricula": {"validators": []}}


class DocumentoSerializer(serializers.ModelSerializer):
    """Lectura de un documento emitido."""

    tipo = serializers.StringRelatedField()
    alumno = AlumnoSerializer(read_only=True)
    emitido_por = serializers.StringRelatedField()

    class Meta:
        model = Documento
        fields = [
            "folio", "tipo", "alumno", "periodo", "fecha", "emitido_por",
            "estado_pago", "monto", "recibo", "observaciones",
            "cancelado", "motivo_cancelacion",
        ]  # fmt: skip


class _PagoMixin:
    """Validación común del control de pago."""

    def validate(self, attrs):
        """Exige folio de recibo cuando el documento está pagado."""
        estado = attrs.get("estado_pago", getattr(self.instance, "estado_pago", None))
        recibo = attrs.get("recibo", getattr(self.instance, "recibo", ""))
        if estado == Documento.Pago.PAGADO and not recibo:
            raise serializers.ValidationError(
                {"recibo": "Indica el folio de recibo si el documento está pagado."}
            )
        return attrs


class PagoSerializer(_PagoMixin, serializers.ModelSerializer):
    """Única parte editable de un documento ya emitido."""

    class Meta:
        model = Documento
        fields = ["estado_pago", "monto", "recibo", "observaciones"]


class EmitirSerializer(_PagoMixin, serializers.Serializer):
    """Entrada para emitir un documento nuevo."""

    alumno = AlumnoSerializer()
    tipo = serializers.PrimaryKeyRelatedField(
        queryset=TipoDocumento.objects.filter(activo=True)
    )
    periodo = serializers.CharField(max_length=60, required=False, allow_blank=True)
    estado_pago = serializers.ChoiceField(choices=Documento.Pago.choices)
    monto = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=0, required=False, default=0
    )
    recibo = serializers.CharField(max_length=60, required=False, allow_blank=True)
    observaciones = serializers.CharField(required=False, allow_blank=True)

    def create(self, validated_data):
        """Delega la emisión a la capa de servicios."""
        alumno = validated_data.pop("alumno")
        tipo = validated_data.pop("tipo")
        return services.emitir_documento(
            usuario=self.context["request"].user,
            tipo=tipo,
            datos_alumno=alumno,
            **validated_data,
        )


class CancelarSerializer(serializers.Serializer):
    """Motivo obligatorio para cancelar."""

    motivo = serializers.CharField(max_length=200)


class VerificacionSerializer(serializers.Serializer):
    """Respuesta pública de verificación (sin datos sensibles)."""

    folio = serializers.CharField()
    encontrado = serializers.BooleanField()
    valido = serializers.BooleanField()
    tipo = serializers.CharField(allow_null=True)
    nombre_parcial = serializers.CharField(allow_null=True)
    fecha = serializers.DateTimeField(allow_null=True)
