"""Serializadores de mantenimiento."""

from rest_framework import serializers

from .models import Avance, Equipo, Solicitud


class _Persona(serializers.Field):
    """Nombre completo si lo hay; si no, el usuario."""

    def __init__(self, **kwargs):
        super().__init__(read_only=True, **kwargs)

    def to_representation(self, value) -> str:
        """El nombre que se muestra."""
        return value.get_full_name() or value.get_username()


class _ConCosto(serializers.ModelSerializer):
    """Lo que se ha gastado solo lo ve quien atiende."""

    COSTOS = ("costo", "gastado")

    def to_representation(self, instance) -> dict:
        """Sin los costos, para los demás."""
        datos = super().to_representation(instance)
        if not self.context["atiende"]:
            datos = {c: v for c, v in datos.items() if c not in self.COSTOS}
        return datos


class AvanceSerializer(_ConCosto):
    """Un paso del seguimiento."""

    usuario = _Persona()

    class Meta:
        model = Avance
        fields = ["id", "estado", "responsable", "nota", "costo", "usuario", "fecha"]


class SolicitudSerializer(serializers.ModelSerializer):
    """Lo que se captura al reportar y lo que sale en la lista."""

    reportada_por = _Persona()
    equipo = serializers.PrimaryKeyRelatedField(
        queryset=Equipo.objects.filter(baja=None), required=False, allow_null=True
    )
    equipo_nombre = serializers.CharField(
        source="equipo.nombre", default=None, read_only=True
    )

    class Meta:
        model = Solicitud
        fields = [
            "id", "folio", "titulo", "lugar", "categoria", "urgente", "detalle",
            "responsable", "estado", "reportada_por", "fecha", "equipo",
            "equipo_nombre",
        ]  # fmt: skip
        read_only_fields = ["responsable", "estado"]


class SolicitudDetalleSerializer(SolicitudSerializer):
    """La solicitud con su historial."""

    avances = AvanceSerializer(many=True, read_only=True)

    class Meta(SolicitudSerializer.Meta):
        fields = [*SolicitudSerializer.Meta.fields, "avances"]


class AtenderSerializer(serializers.ModelSerializer):
    """Lo que manda quien la atiende."""

    costo = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=0, required=False, allow_null=True
    )

    class Meta:
        model = Avance
        fields = ["estado", "responsable", "nota", "costo"]

    def validate(self, attrs):
        """Cerrarla exige decir qué se hizo o por qué se descarta."""
        if attrs["estado"] not in Solicitud.ABIERTAS and not attrs.get("nota"):
            raise serializers.ValidationError(
                {"nota": "Escribe qué se hizo o por qué se descarta."}
            )
        return attrs


class EquipoSerializer(_ConCosto):
    """Un equipo y cómo está; si se agrega y no sirve, se dice qué tiene."""

    por_reparar = serializers.BooleanField(read_only=True, default=False)
    gastado = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True, default=None
    )
    falla = serializers.CharField(
        max_length=120, required=False, allow_blank=True, write_only=True
    )

    class Meta:
        model = Equipo
        fields = [
            "id", "nombre", "lugar", "numero", "marca", "materias", "por_reparar",
            "gastado", "baja", "motivo_baja", "falla",
        ]  # fmt: skip
        read_only_fields = ["baja", "motivo_baja"]

    def _otros(self):
        """Los demás equipos: sus propios datos sí se corrigen."""
        return Equipo.objects.exclude(pk=self.instance.pk if self.instance else None)

    def validate_lugar(self, lugar) -> str:
        """Como ya se escribió: así un taller no sale dos veces en el resumen."""
        lugar = " ".join(lugar.split())
        ya = self._otros().filter(lugar__iexact=lugar).first()
        return ya.lugar if ya else lugar

    def validate_numero(self, numero) -> str:
        """El número de inventario es de uno solo."""
        if numero and (otro := self._otros().filter(numero__iexact=numero).first()):
            msg = f"Ese número ya lo tiene {otro}."
            raise serializers.ValidationError(msg)
        return numero


class EquipoDetalleSerializer(EquipoSerializer):
    """El equipo con sus fallas, para quien las atiende."""

    fallas = serializers.SerializerMethodField()

    class Meta(EquipoSerializer.Meta):
        fields = [*EquipoSerializer.Meta.fields, "fallas"]

    def get_fallas(self, equipo) -> list[dict]:
        """Cada quien sigue solo las suyas; quien atiende, todas."""
        if not self.context["atiende"]:
            return []
        suyas = equipo.fallas.select_related("reportada_por", "equipo")
        return SolicitudSerializer(suyas, many=True, context=self.context).data


class BajaSerializer(serializers.Serializer):
    """Por qué ya no se usa."""

    motivo = serializers.CharField(max_length=300)
