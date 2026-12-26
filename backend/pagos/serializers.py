"""Serializadores de pagos."""

from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from constancias.models import Alumno
from constancias.pdf import caracteres_no_imprimibles

from .models import Concepto, Ficha, Pago


class ConceptoSerializer(serializers.ModelSerializer):
    """El catálogo de lo que se cobra."""

    class Meta:
        model = Concepto
        fields = ["id", "clave", "nombre", "precio", "es_inscripcion", "activo"]

    def validate_nombre(self, valor: str) -> str:
        """Solo caracteres que el PDF dibuja."""
        if raros := caracteres_no_imprimibles(valor):
            msg = f"Quita estos caracteres, no salen en la ficha: {raros}"
            raise serializers.ValidationError(msg)
        return valor

    def validate_clave(self, valor: int) -> int:
        """Va dentro de las referencias ya entregadas: no cambia."""
        if self.instance and valor != self.instance.clave:
            raise serializers.ValidationError("La clave de un concepto no se cambia.")
        return valor


class AlumnoSerializer(serializers.ModelSerializer):
    """De quién es la ficha."""

    class Meta:
        model = Alumno
        fields = ["matricula", "nombre"]


class PagoSerializer(serializers.ModelSerializer):
    """El depósito, quién lo confirmó y, si fue el caso, quién lo anuló."""

    confirmado_por = serializers.StringRelatedField()
    anulado_por = serializers.StringRelatedField()

    class Meta:
        model = Pago
        fields = [
            "id", "fecha", "monto", "clave", "motivo", "confirmado_por", "confirmado",
            "motivo_anulacion", "anulado_por", "anulado",
        ]  # fmt: skip


class FichaSerializer(serializers.ModelSerializer):
    """Una ficha con sus pagos: el vigente y los anulados."""

    alumno = AlumnoSerializer()
    concepto = serializers.StringRelatedField()
    creada_por = serializers.StringRelatedField()
    pagos = PagoSerializer(many=True)

    class Meta:
        model = Ficha
        fields = [
            "id", "referencia", "alumno", "concepto", "monto", "creada", "vence",
            "avisada", "situacion", "creada_por", "pagos",
        ]  # fmt: skip


class NuevaFichaSerializer(serializers.Serializer):
    """Para quién y de qué. El precio sale del catálogo."""

    matricula = serializers.SlugRelatedField(
        slug_field="matricula",
        queryset=Alumno.objects.all(),
        error_messages={"does_not_exist": "No hay ningún alumno con esa matrícula."},
    )
    concepto = serializers.PrimaryKeyRelatedField(
        queryset=Concepto.objects.filter(activo=True),
        error_messages={"does_not_exist": "Ese concepto ya no se cobra."},
    )


class AvisoSerializer(serializers.Serializer):
    """Si el alumno avisó que ya transfirió; ``false`` lo quita."""

    avisada = serializers.BooleanField()


class ConfirmarSerializer(serializers.Serializer):
    """Lo que dice el estado de cuenta."""

    # Una sola forma de escribirla: así se nota si el mismo depósito ya se usó.
    clave = serializers.RegexField(
        r"^[0-9A-Za-z -]{1,40}\Z",
        error_messages={"invalid": "Escribe solo letras, números y guiones."},
    )
    fecha = serializers.DateField()
    monto = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=Decimal("0.01")
    )
    motivo = serializers.CharField(max_length=300, allow_blank=True, default="")

    def validate_clave(self, valor: str) -> str:
        """Sin espacios y en mayúsculas."""
        return valor.replace(" ", "").upper()

    def validate_fecha(self, valor):
        """Nadie paga mañana."""
        if valor > timezone.localdate():
            raise serializers.ValidationError("La fecha no puede ser futura.")
        return valor


class AnularSerializer(serializers.Serializer):
    """Qué confirmación se anula y por qué."""

    pago = serializers.IntegerField()
    motivo = serializers.CharField(max_length=300)
