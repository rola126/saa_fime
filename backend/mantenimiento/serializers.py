"""Serializadores de mantenimiento."""

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from compras.services import producto_para_comprar

from . import insumos
from .models import (
    Avance,
    Equipo,
    Insumo,
    Movimiento,
    Revision,
    Rutina,
    Solicitud,
)


def como_ya_se_escribio(lugar: str, *otros, campo="lugar") -> str:
    """Así un mismo lugar no sale dos veces en los resúmenes."""
    lugar = " ".join(lugar.split())
    for qs in otros:
        if ya := qs.filter(**{f"{campo}__iexact": lugar}).first():
            return getattr(ya, campo)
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

    reportada_por = serializers.SerializerMethodField()
    alumno_matricula = serializers.SerializerMethodField()
    fotos = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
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
            "responsable", "estado", "reportada_por", "alumno_matricula", "fotos",
            "fecha", "equipo", "equipo_nombre",
        ]  # fmt: skip
        read_only_fields = ["responsable", "estado"]

    def get_reportada_por(self, obj) -> str:
        """Nombre del trabajador o del alumno que reportó la falla."""
        if obj.reportada_por_id:
            return obj.reportada_por.get_full_name() or obj.reportada_por.get_username()
        if obj.alumno_nombre:
            return f"Alumno: {obj.alumno_nombre}"
        return "Alumno"

    def get_alumno_matricula(self, obj) -> str:
        """Matrícula para enlazar al expediente si fue un alumno."""
        if obj.reportada_por_alumno_id:
            return obj.reportada_por_alumno.matricula
        return ""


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


class _AlmacenField(serializers.CharField):
    """Un almacén se da de alta al escribirlo."""

    def __init__(self, **kwargs):
        super().__init__(max_length=120, **kwargs)

    def to_internal_value(self, data) -> str:
        """Como ya se escribió."""
        nombre = super().to_internal_value(data)
        return como_ya_se_escribio(
            nombre, Insumo.objects, Movimiento.objects, campo="almacen"
        )


def _cantidad(**kwargs) -> serializers.DecimalField:
    return serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=0, **kwargs
    )


class InsumoSerializer(serializers.ModelSerializer):
    """Un insumo, cuánto hay y cuánto conviene pedir."""

    nombre = serializers.CharField(source="producto.nombre", max_length=120)
    almacen = _AlmacenField()
    minimo = _cantidad()
    deseado = _cantidad()
    hay = _cantidad(default=0)
    por_llegar = _cantidad(read_only=True)
    falta = serializers.SerializerMethodField()

    class Meta:
        model = Insumo
        fields = [
            "id", "nombre", "tipo", "unidad", "almacen", "minimo", "deseado", "activo",
            "hay", "por_llegar", "falta",
        ]  # fmt: skip

    def get_falta(self, insumo) -> str:
        """Lo que se propone pedir, como la reposición de Dolibarr."""
        return str(max(insumo.deseado - insumo.hay - insumo.por_llegar, 0))

    def validate(self, attrs):
        """Si se pide al llegar al límite, tiene que quedar arriba de él."""
        minimo = attrs.get("minimo", getattr(self.instance, "minimo", None))
        deseado = attrs.get("deseado", getattr(self.instance, "deseado", None))
        if deseado <= minimo:
            msg = "Tiene que ser más que el límite para avisar."
            raise serializers.ValidationError({"deseado": msg})
        return attrs

    def create(self, validated_data):
        """Con lo que hay hoy, que es su primer conteo."""
        hay = validated_data.pop("hay")
        nombre = " ".join(validated_data.pop("producto")["nombre"].split())
        producto = producto_para_comprar(
            nombre, validated_data["unidad"], campo="nombre"
        )
        if Insumo.objects.filter(producto=producto).exists():
            msg = "Ya está en la lista. Si no lo ves, búscalo en «Ya no se usan»."
            raise serializers.ValidationError({"nombre": msg})
        insumo = Insumo.objects.create(producto=producto, **validated_data)
        insumos.mover(
            insumo,
            self.context["request"].user,
            tipo=Movimiento.Tipo.CONTEO,
            cantidad=hay,
            almacen=insumo.almacen,
            nota="Lo que había al empezar",
        )
        return insumo

    def update(self, instance, validated_data):
        """El nombre se cambia en el catálogo, y lo que hay, con sus movimientos."""
        validated_data.pop("producto", None)
        validated_data.pop("hay", None)
        return super().update(instance, validated_data)


class MovimientoSerializer(serializers.ModelSerializer):
    """Qué pasó, cuánto, dónde y quién."""

    usuario = _Persona()

    class Meta:
        model = Movimiento
        fields = ["id", "tipo", "cantidad", "almacen", "nota", "usuario", "fecha"]


class InsumoDetalleSerializer(InsumoSerializer):
    """El insumo con lo que hay en cada almacén y sus últimos movimientos."""

    almacenes = serializers.SerializerMethodField()
    usado = serializers.SerializerMethodField()
    movimientos = serializers.SerializerMethodField()

    class Meta(InsumoSerializer.Meta):
        fields = [*InsumoSerializer.Meta.fields, "almacenes", "usado", "movimientos"]

    def get_almacenes(self, insumo) -> list[dict]:
        """El suyo sale aunque esté vacío."""
        hay = {insumo.almacen: 0, **insumos.por_almacen(insumo)}
        return [{"almacen": a, "hay": str(n)} for a, n in sorted(hay.items())]

    def get_usado(self, insumo) -> str:
        """Lo que salió en los últimos 30 días, para saber cuánto debe haber."""
        return str(insumos.usado(insumo))

    def get_movimientos(self, insumo) -> list[dict]:
        """Los veinte últimos."""
        ultimos = insumo.movimientos.select_related("usuario")[:20]
        return MovimientoSerializer(ultimos, many=True).data


class MoverSerializer(serializers.Serializer):
    """Un movimiento a mano."""

    tipo = serializers.ChoiceField(Movimiento.Tipo.choices)
    cantidad = _cantidad()
    almacen = _AlmacenField()
    destino = _AlmacenField(allow_blank=True, default="")
    nota = serializers.CharField(max_length=300, allow_blank=True, default="")

    def validate(self, attrs):
        """Lo que sale dice para qué; lo que se cambia, a dónde."""
        tipo, falta = attrs["tipo"], {}
        if not attrs["cantidad"] and tipo != Movimiento.Tipo.CONTEO:
            falta["cantidad"] = "Escribe cuánto."
        if tipo == Movimiento.Tipo.SALIDA and not attrs["nota"]:
            falta["nota"] = "Escribe para qué o quién se lo llevó."
        if tipo != Movimiento.Tipo.TRASLADO:
            attrs["destino"] = ""
        elif attrs["destino"] in ("", attrs["almacen"]):
            falta["destino"] = "Escribe a qué otro almacén."
        if falta:
            raise serializers.ValidationError(falta)
        return attrs


class _ContadoSerializer(serializers.Serializer):
    """Cuánto había de verdad de uno."""

    insumo = serializers.PrimaryKeyRelatedField(queryset=Insumo.objects.all())
    cantidad = _cantidad()


class ContarSerializer(serializers.Serializer):
    """El inventario físico de un almacén; lo que no se contó no se manda."""

    almacen = _AlmacenField()
    contados = _ContadoSerializer(many=True, allow_empty=False, max_length=1000)
