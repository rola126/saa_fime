"""Lo que se manda y se recibe de las órdenes y los proveedores."""

from rest_framework import serializers

from constancias.serializers import _imprimible
from pagos.models import Tercero

from .models import CENTAVO, Orden, Renglon


class _Texto(serializers.CharField):
    """En un renglón, sin espacios de más y con lo que el PDF sabe dibujar."""

    def to_internal_value(self, data) -> str:
        """Lo deja en su forma única: así no se repite un nombre."""
        return _imprimible(" ".join(super().to_internal_value(data).split()))


class _Rfc(serializers.RegexField):
    """De persona o de empresa, siempre en mayúsculas."""

    def __init__(self, **opciones):
        msg = "Son 12 o 13 letras y números, sin guiones ni espacios."
        patron = r"^[A-ZÑ&]{3,4}[0-9]{6}[A-Z0-9]{3}\Z"
        super().__init__(patron, error_messages={"invalid": msg}, **opciones)

    def to_internal_value(self, data) -> str:
        """Lo deja en su forma única."""
        return super().to_internal_value(data).upper()


class ProveedorSerializer(serializers.ModelSerializer):
    """A quién se le compra."""

    nombre = _Texto(max_length=200)
    rfc = _Rfc(required=False, allow_blank=True)
    telefono = _Texto(max_length=30, required=False, allow_blank=True)

    class Meta:
        model = Tercero
        fields = ["id", "nombre", "rfc", "telefono", "correo"]

    def validate_nombre(self, valor: str) -> str:
        """Clientes y proveedores están en la misma lista: el nombre no se repite."""
        otros = Tercero.objects.filter(nombre__iexact=valor)
        if self.instance:
            otros = otros.exclude(pk=self.instance.pk)
        else:  # si hasta hoy solo era cliente, será las dos cosas
            otros = otros.filter(es_proveedor=True)
        if otros.exists():
            raise serializers.ValidationError("Ya hay alguien registrado así.")
        return valor

    def create(self, validated_data):
        """Si ya era cliente, es el mismo."""
        proveedor, _ = Tercero.objects.update_or_create(
            nombre__iexact=validated_data["nombre"],
            defaults={**validated_data, "es_proveedor": True},
        )
        return proveedor


class RenglonSerializer(serializers.ModelSerializer):
    """Una cosa de las que se piden."""

    nombre = _Texto(max_length=120)
    unidad = _Texto(max_length=20, allow_blank=True, default="")
    cantidad = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=CENTAVO
    )
    costo = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=CENTAVO)
    importe = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta:
        model = Renglon
        fields = ["nombre", "unidad", "cantidad", "costo", "importe"]


class NuevaOrdenSerializer(serializers.ModelSerializer):
    """Lo que se captura; el proveedor y los productos nuevos se registran solos."""

    proveedor = _Texto(max_length=200)
    renglones = RenglonSerializer(many=True, allow_empty=False, max_length=40)
    notas = _Texto(max_length=500, allow_blank=True, default="")
    iva = serializers.ChoiceField(Orden.Iva)

    class Meta:
        model = Orden
        fields = ["proveedor", "renglones", "iva", "notas"]


class OrdenSerializer(serializers.ModelSerializer):
    """La orden completa y lo que le ha pasado."""

    folio = serializers.CharField()
    proveedor = ProveedorSerializer()
    renglones = RenglonSerializer(many=True)
    situacion = serializers.CharField()
    subtotal = serializers.DecimalField(max_digits=18, decimal_places=2)
    monto_iva = serializers.DecimalField(max_digits=18, decimal_places=2)
    total = serializers.DecimalField(max_digits=18, decimal_places=2)
    creada_por = serializers.StringRelatedField()
    autorizada_por = serializers.StringRelatedField()
    recibida_por = serializers.StringRelatedField()
    cancelada_por = serializers.StringRelatedField()

    class Meta:
        model = Orden
        fields = [
            "id", "folio", "proveedor", "renglones", "iva", "subtotal", "monto_iva",
            "total", "notas", "situacion", "cambiada", "creada", "creada_por",
            "autorizada", "autorizada_por", "recibida", "recibida_por", "cancelada",
            "cancelada_por", "motivo",
        ]  # fmt: skip


class AutorizarSerializer(serializers.Serializer):
    """Cuál versión vio quien la autoriza."""

    cambiada = serializers.DateTimeField()


class RecibirSerializer(serializers.Serializer):
    """Qué día llegó."""

    fecha = serializers.DateField()


class CancelarSerializer(serializers.Serializer):
    """Por qué ya no se compra."""

    motivo = serializers.CharField(max_length=300)
