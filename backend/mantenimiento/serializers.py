"""Serializadores de mantenimiento."""

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from .models import Avance, Equipo, Revision, Rutina, Solicitud


def como_ya_se_escribio(lugar: str, *otros) -> str:
    """Así un mismo lugar no sale dos veces en los resúmenes."""
    lugar = " ".join(lugar.split())
    for qs in otros:
        if ya := qs.filter(lugar__iexact=lugar).first():
            return ya.lugar
    return lugar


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
        """Como ya se escribió."""
        return como_ya_se_escribio(lugar, self._otros())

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


class RutinaSerializer(serializers.ModelSerializer):
    """Qué se hace, dónde, cada cuánto y quién."""

    nombre = serializers.CharField(source="__str__", read_only=True)
    categoria = serializers.ChoiceField(Solicitud.Categoria.choices)
    equipo = serializers.PrimaryKeyRelatedField(
        queryset=Equipo.objects.filter(baja=None), required=False, allow_null=True
    )
    equipo_nombre = serializers.CharField(
        source="equipo.nombre", default=None, read_only=True
    )
    quien = serializers.PrimaryKeyRelatedField(
        queryset=get_user_model().objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    quien_nombre = _Persona(source="quien")
    cada_texto = serializers.CharField(source="get_cada_display", read_only=True)

    class Meta:
        model = Rutina
        fields = [
            "id", "nombre", "titulo", "lugar", "equipo", "equipo_nombre", "categoria",
            "puntos", "cada", "cada_texto", "toca", "quien", "quien_nombre", "activa",
        ]  # fmt: skip

    def validate_toca(self, toca):
        """La que ya va atrasada se puede corregir; una nueva no nace atrasada."""
        ya = self.instance and self.instance.toca == toca
        if toca < timezone.localdate() and not ya:
            msg = "Pon un día de hoy en adelante."
            raise serializers.ValidationError(msg)
        return toca

    def validate_puntos(self, puntos) -> str:
        """Uno por renglón, sin repetir ni dejar vacíos."""
        limpios = [" ".join(p.split()) for p in puntos.splitlines()]
        limpios = list(dict.fromkeys(p for p in limpios if p))
        largo = Solicitud._meta.get_field("punto").max_length
        if any(len(p) > largo for p in limpios):
            msg = f"Cada renglón puede llevar hasta {largo} letras."
            raise serializers.ValidationError(msg)
        return "\n".join(limpios)

    def validate(self, attrs):
        """El lugar del equipo manda; y al volver a programarla, no nace atrasada."""
        equipo = attrs.get("equipo", self.instance and self.instance.equipo)
        if equipo:
            attrs["lugar"] = equipo.lugar
        elif "lugar" in attrs:
            attrs["lugar"] = como_ya_se_escribio(
                attrs["lugar"], Equipo.objects, Rutina.objects
            )
        vuelve = self.instance and not self.instance.activa and attrs.get("activa")
        if vuelve and "toca" not in attrs:
            attrs["toca"] = max(self.instance.toca, timezone.localdate())
        return attrs


class RevisionSerializer(serializers.ModelSerializer):
    """Una vez que se hizo."""

    usuario = _Persona()

    class Meta:
        model = Revision
        fields = ["id", "tocaba", "fecha", "usuario", "mal", "nota"]


class RutinaDetalleSerializer(RutinaSerializer):
    """La rutina con lo que falta arreglar y las últimas veces que se hizo."""

    revisiones = serializers.SerializerMethodField()
    fallas = serializers.SerializerMethodField()

    class Meta(RutinaSerializer.Meta):
        fields = [*RutinaSerializer.Meta.fields, "revisiones", "fallas"]

    def get_revisiones(self, rutina) -> list[dict]:
        """Las diez últimas."""
        ultimas = rutina.revisiones.select_related("usuario")[:10]
        return RevisionSerializer(ultimas, many=True).data

    def get_fallas(self, rutina) -> list[dict]:
        """Lo que ya se reportó de cada punto y sigue sin arreglarse."""
        abiertas = rutina.fallas.filter(estado__in=Solicitud.ABIERTAS)
        return [{"punto": f.punto, "folio": f.folio} for f in abiertas]


class _MalSerializer(serializers.Serializer):
    """Un punto que salió mal y qué tiene."""

    punto = serializers.CharField(max_length=120)
    falla = serializers.CharField(max_length=120, allow_blank=True, default="")
    urgente = serializers.BooleanField(default=False)


class HacerSerializer(serializers.Serializer):
    """Lo que manda quien la hizo; ``toca`` es el día que veía en su pantalla."""

    toca = serializers.DateField()
    mal = _MalSerializer(many=True, required=False, default=list)
    nota = serializers.CharField(max_length=2000, allow_blank=True, default="")
