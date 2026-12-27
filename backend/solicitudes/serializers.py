"""Lo que se manda y se recibe: por un lado el alumno, por otro la secretaria."""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as ErrorDeDjango
from django.utils import timezone
from rest_framework import serializers

from constancias.models import Alumno, Documento, TipoDocumento
from constancias.serializers import (
    CampoTipoSerializer,
    etiqueta_corta,
    limpiar_campos,
    mostrar,
)
from pagos.models import Adeudo
from pagos.serializers import AvisoPublicoSerializer

from . import services
from .models import Solicitud


# --- El alumno --------------------------------------------------------------
class MatriculaSerializer(serializers.Serializer):
    """Quién dice ser."""

    matricula = serializers.CharField(max_length=20)


class EntradaSerializer(MatriculaSerializer):
    """Matrícula y contraseña."""

    contrasena = serializers.CharField(max_length=128, trim_whitespace=False)


class ContrasenaSerializer(EntradaSerializer):
    """La contraseña nueva, con el código que se le dio."""

    codigo = serializers.CharField(max_length=20)

    def validate_contrasena(self, valor: str) -> str:
        """Las mismas reglas que para el personal."""
        try:
            validate_password(valor)
        except ErrorDeDjango as error:
            raise serializers.ValidationError(error.messages) from error
        return valor


class PedirSerializer(serializers.Serializer):
    """Qué documento, y lo que el sistema no sabe para hacerlo."""

    tipo = serializers.PrimaryKeyRelatedField(queryset=TipoDocumento.objects.all())
    campos = serializers.DictField(
        child=serializers.CharField(allow_blank=True, max_length=2000),
        required=False,
        default=dict,
    )

    def validate_tipo(self, tipo):
        """Solo lo que se puede pedir en línea y le corresponde."""
        if tipo not in services.que_puede_pedir(self.context["alumno"]):
            msg = "Este documento no lo puedes pedir en línea. Pregunta en ventanilla."
            raise serializers.ValidationError(msg)
        return tipo

    def validate(self, attrs):
        """Los datos con las mismas reglas que al emitirlo."""
        alumno, tipo = self.context["alumno"], attrs["tipo"]
        duracion = services.duracion_de(alumno)
        attrs["campos"] = limpiar_campos(
            services.por_llenar(tipo, alumno, duracion),
            attrs["campos"],
            alumno,
            duracion,
            timezone.localdate(),
        )
        return attrs


class FichaDeAlumnoSerializer(AvisoPublicoSerializer):
    """Lo mismo que ve con su enlace, y el código para abrirlo."""

    class Meta(AvisoPublicoSerializer.Meta):
        fields = ["codigo", *AvisoPublicoSerializer.Meta.fields]


class AdeudoDeAlumnoSerializer(serializers.ModelSerializer):
    """Algo que debe."""

    concepto = serializers.CharField(source="__str__")
    limite = serializers.DateField()
    saldo = serializers.DecimalField(max_digits=8, decimal_places=2)
    parcialidades = serializers.BooleanField(source="concepto.en_parcialidades")

    class Meta:
        model = Adeudo
        fields = ["id", "concepto", "monto", "saldo", "parcialidades", "limite"]


class SolicitudDeAlumnoSerializer(serializers.ModelSerializer):
    """En qué va lo que pidió."""

    tipo = serializers.StringRelatedField()
    lleva_pago = serializers.BooleanField(source="tipo.lleva_pago")
    documento = serializers.SerializerMethodField()
    ficha = serializers.SerializerMethodField()

    class Meta:
        model = Solicitud
        fields = [
            "id", "tipo", "lleva_pago", "creada", "situacion", "rechazo",
            "documento", "ficha",
        ]  # fmt: skip

    def get_documento(self, obj) -> str | None:
        """Su código, solo si ya lo puede descargar."""
        return obj.documento.codigo if obj.situacion == "lista" else None

    def get_ficha(self, obj) -> dict | None:
        """Con la que se paga, si ya se la hicieron."""
        ficha = getattr(obj.documento, "ficha", None)
        if ficha is None or not self.context["con_pagos"]:
            return None
        return FichaDeAlumnoSerializer(ficha).data


class TipoEnLineaSerializer(serializers.ModelSerializer):
    """Un documento que puede pedir, solo con lo que tiene que llenar."""

    campos = serializers.SerializerMethodField()

    class Meta:
        model = TipoDocumento
        fields = ["id", "nombre", "lleva_pago", "campos"]

    def get_campos(self, tipo) -> list[dict]:
        """Lo que ya se sabe de él no se le pregunta."""
        campos = services.por_llenar(
            tipo, self.context["alumno"], self.context["duracion"]
        )
        return CampoTipoSerializer(campos, many=True).data


# --- La secretaria ----------------------------------------------------------
class AlumnoSerializer(serializers.ModelSerializer):
    """Quién lo pidió."""

    class Meta:
        model = Alumno
        fields = ["matricula", "nombre"]


class SolicitudSerializer(serializers.ModelSerializer):
    """Lo que pidió un alumno, para atenderlo."""

    alumno = AlumnoSerializer()
    tipo = serializers.StringRelatedField()
    detalles = serializers.SerializerMethodField()
    documento = serializers.SerializerMethodField()
    atendida_por = serializers.StringRelatedField()

    class Meta:
        model = Solicitud
        fields = [
            "id", "alumno", "tipo", "creada", "situacion", "detalles", "documento",
            "rechazo", "atendida", "atendida_por",
        ]  # fmt: skip

    def get_detalles(self, obj) -> list[dict]:
        """Lo que llenó, con su etiqueta."""
        duracion = {"duracion": services.duracion_de(obj.alumno)}
        return [
            {
                "etiqueta": etiqueta_corta(c.etiqueta),
                "valor": mostrar(c, obj.campos[c.clave], duracion),
            }
            for c in obj.tipo.campos.all()
            if obj.campos.get(c.clave)
        ]

    def get_documento(self, obj) -> str | None:
        """El folio o el código del que se le hizo."""
        return obj.documento and (obj.documento.folio or obj.documento.codigo)


class RechazarSerializer(serializers.Serializer):
    """Por qué no se puede. Lo lee el alumno."""

    motivo = serializers.CharField(max_length=300)


class DarCodigoSerializer(serializers.Serializer):
    """A quién se le da su código para entrar."""

    matricula = serializers.SlugRelatedField(
        slug_field="matricula",
        queryset=Alumno.objects.all(),
        error_messages={"does_not_exist": "No hay ningún alumno con esa matrícula."},
    )


def captura_de(solicitud: Solicitud) -> dict:
    """Lo que ya se sabe, en la forma en que lo recibe «Nuevo documento»."""
    alumno = solicitud.alumno
    # Si se canceló uno ya pagado, el nuevo sale con ese pago: no se le cobra otra vez.
    ficha = getattr(solicitud.documento, "ficha", None)
    pagada = ficha is not None and ficha.pago is not None
    return {
        "alumno": {
            clave: getattr(alumno, clave)
            for clave in ("matricula", "nombre", "carrera", "plan")
        },
        "tipo": solicitud.tipo_id,
        "campos": solicitud.campos,
        "foto": "",
        "estado_pago": Documento.Pago.PAGADO if pagada else Documento.Pago.PENDIENTE,
        "recibo": ficha.referencia if pagada else "",
        "observaciones": "",
    }
