"""Serializadores para recursos reservables, reservas y opciones."""

from django.contrib.auth import get_user_model
from rest_framework import serializers

from horarios.models import Salon
from mantenimiento.models import Equipo

from .models import Recurso, Reserva

User = get_user_model()


def _nombre_de(usuario) -> str:
    if not usuario:
        return ""
    return usuario.get_full_name() or usuario.username


class RecursoSerializer(serializers.ModelSerializer):
    """Espacio o recurso reservable con vínculo opcional a salón o equipo."""

    salon_nombre = serializers.CharField(source="salon.nombre", read_only=True)
    equipo_nombre = serializers.CharField(source="equipo.nombre", read_only=True)
    responsable_nombre = serializers.SerializerMethodField()
    en_uso_ahora = serializers.SerializerMethodField()

    class Meta:
        model = Recurso
        fields = (
            "id",
            "nombre",
            "tipo",
            "ubicacion",
            "capacidad",
            "salon",
            "salon_nombre",
            "equipo",
            "equipo_nombre",
            "requiere_autorizacion",
            "responsable",
            "responsable_nombre",
            "notas",
            "activo",
            "en_uso_ahora",
        )

    def get_responsable_nombre(self, obj: Recurso) -> str:
        """Nombre visible del responsable del recurso."""
        return _nombre_de(obj.responsable)

    def get_en_uso_ahora(self, obj: Recurso) -> dict | None:
        """Reserva en estado ``en_uso`` actual, precargada en ``_en_uso_actual``."""
        actual = getattr(obj, "_en_uso_actual", None)
        if not actual:
            return None
        return {
            "id": actual.pk,
            "folio": actual.folio,
            "quien": actual.quien,
            "fecha": actual.fecha.isoformat(),
            "hora_fin": actual.hora_fin.strftime("%H:%M"),
            "retrasada": actual.retrasada,
        }

    def validate(self, attrs):
        """Hereda capacidad del salón ligado si no se especificó."""
        salon = attrs.get("salon")
        if (
            salon is not None
            and attrs.get("capacidad") is None
            and salon.lugares is not None
            and (self.instance is None or self.instance.capacidad is None)
        ):
            attrs["capacidad"] = salon.lugares
        return attrs


class ReservaSerializer(serializers.ModelSerializer):
    """Reserva de espacio o préstamo de recurso."""

    folio = serializers.CharField(read_only=True)
    recurso_nombre = serializers.CharField(source="recurso.nombre", read_only=True)
    recurso_tipo = serializers.CharField(source="recurso.tipo", read_only=True)
    recurso_ubicacion = serializers.CharField(
        source="recurso.ubicacion", read_only=True
    )
    solicitante_username = serializers.CharField(
        source="solicitante.username", read_only=True
    )
    quien = serializers.CharField(read_only=True)
    estado_texto = serializers.CharField(source="get_estado_display", read_only=True)
    retrasada = serializers.BooleanField(read_only=True)
    autorizada_por_nombre = serializers.SerializerMethodField()
    entregada_por_nombre = serializers.SerializerMethodField()
    devuelta_a_nombre = serializers.SerializerMethodField()

    class Meta:
        model = Reserva
        fields = (
            "id",
            "folio",
            "recurso",
            "recurso_nombre",
            "recurso_tipo",
            "recurso_ubicacion",
            "fecha",
            "hora_inicio",
            "hora_fin",
            "motivo",
            "solicitante",
            "solicitante_username",
            "solicitante_nombre",
            "quien",
            "area",
            "asistentes",
            "estado",
            "estado_texto",
            "retrasada",
            "notas",
            "autorizada_por",
            "autorizada_por_nombre",
            "autorizada_en",
            "motivo_rechazo",
            "entregada_por",
            "entregada_por_nombre",
            "entregada_en",
            "devuelta_a",
            "devuelta_a_nombre",
            "devuelta_en",
            "nota_devolucion",
            "creada",
            "actualizada",
        )
        read_only_fields = (
            "folio",
            "solicitante",
            "estado",
            "autorizada_por",
            "autorizada_en",
            "motivo_rechazo",
            "entregada_por",
            "entregada_en",
            "devuelta_a",
            "devuelta_en",
            "nota_devolucion",
            "creada",
            "actualizada",
        )

    def get_autorizada_por_nombre(self, obj: Reserva) -> str:
        """Nombre de quien autorizó la reserva."""
        return _nombre_de(obj.autorizada_por)

    def get_entregada_por_nombre(self, obj: Reserva) -> str:
        """Nombre de quien registró la entrega o inicio de uso."""
        return _nombre_de(obj.entregada_por)

    def get_devuelta_a_nombre(self, obj: Reserva) -> str:
        """Nombre de quien recibió la devolución o cerró la reserva."""
        return _nombre_de(obj.devuelta_a)


class MotivoReservaSerializer(serializers.Serializer):
    """Motivo obligatorio al rechazar o cancelar una reserva."""

    motivo = serializers.CharField(max_length=300)

    def validate_motivo(self, valor: str) -> str:
        """No permite motivos en blanco."""
        limpio = valor.strip()
        if not limpio:
            raise serializers.ValidationError("Escribe el motivo.")
        return limpio


class DevolverReservaSerializer(serializers.Serializer):
    """Nota opcional al registrar devolución o cierre."""

    nota_devolucion = serializers.CharField(
        max_length=300, required=False, allow_blank=True, default=""
    )


class SalonOpcionSerializer(serializers.ModelSerializer):
    """Opción compacta de salón de Horarios."""

    class Meta:
        model = Salon
        fields = ("id", "nombre", "tipo", "lugares")


class EquipoOpcionSerializer(serializers.ModelSerializer):
    """Opción compacta de equipo de Mantenimiento."""

    class Meta:
        model = Equipo
        fields = ("id", "nombre", "lugar", "numero")


class UsuarioOpcionSerializer(serializers.ModelSerializer):
    """Opción compacta de usuario activo del sistema."""

    nombre = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "username", "nombre")

    def get_nombre(self, obj) -> str:
        """Nombre completo o usuario."""
        return _nombre_de(obj)
