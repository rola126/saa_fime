"""Serializadores de las evidencias."""

from django.utils import timezone
from rest_framework import serializers

from capacitacion.serializers import ConstanciaPdfSerializer
from constancias.models import Empleado

from .models import DURAN, Evidencia


class EvidenciaSerializer(serializers.ModelSerializer):
    """Qué es, de cuándo y, al subirla, su PDF."""

    class Meta:
        model = Evidencia
        fields = ["id", "tipo", "nombre", "fecha", "termino"]

    def validate(self, attrs):
        """Las fechas en orden, y el día en que terminó solo en lo que dura."""

        def queda(campo):
            return attrs.get(campo, getattr(self.instance, campo, None))

        if queda("fecha") > timezone.localdate():
            raise serializers.ValidationError({"fecha": "Ese día todavía no llega."})
        if queda("tipo") not in DURAN:
            attrs["termino"] = None
        elif queda("termino") and queda("termino") < queda("fecha"):
            raise serializers.ValidationError(
                {"termino": "No puede terminar antes de empezar."}
            )
        return attrs


class SubirEvidenciaSerializer(ConstanciaPdfSerializer, EvidenciaSerializer):
    """Una nueva, con su archivo."""

    class Meta(EvidenciaSerializer.Meta):
        fields = [*EvidenciaSerializer.Meta.fields, "archivo"]


class EsPtcSerializer(serializers.Serializer):
    """Quién entra a la lista o sale de ella."""

    empleado = serializers.PrimaryKeyRelatedField(queryset=Empleado.objects.all())
    va = serializers.BooleanField()
