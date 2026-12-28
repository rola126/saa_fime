"""Serializadores de rubros, centros, gastos directos, clasificaciones y cierres."""

import os
import re

from django.db.models import Q
from rest_framework import serializers

from compras.models import Orden
from pagos.models import Concepto
from pagos.serializers import _no_futura

from .models import (
    CentroCosto,
    CierreMensual,
    GastoDirecto,
    Rubro,
)

MAX_PDF_BYTES = 10 * 1024 * 1024


def _nombre(usuario) -> str:
    if not usuario:
        return ""
    return usuario.get_full_name() or usuario.username


class RubroSerializer(serializers.ModelSerializer):
    """Rubro contable de ingreso o egreso."""

    tipo_texto = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = Rubro
        fields = (
            "id",
            "codigo",
            "nombre",
            "tipo",
            "tipo_texto",
            "descripcion",
            "orden",
            "activo",
        )


class CentroCostoSerializer(serializers.ModelSerializer):
    """Centro de costo para imputar egresos por área."""

    class Meta:
        model = CentroCosto
        fields = ("id", "clave", "nombre", "orden", "activo")


class GastoDirectoSerializer(serializers.ModelSerializer):
    """Gasto directo (comisión bancaria, servicio, viáticos) sin efectivo."""

    folio = serializers.CharField(read_only=True)
    rubro_codigo = serializers.CharField(source="rubro.codigo", read_only=True)
    rubro_nombre = serializers.CharField(source="rubro.nombre", read_only=True)
    centro_clave = serializers.CharField(source="centro.clave", read_only=True)
    centro_nombre = serializers.CharField(source="centro.nombre", read_only=True)
    tipo_texto = serializers.CharField(source="get_tipo_display", read_only=True)
    medio_texto = serializers.CharField(source="get_medio_display", read_only=True)
    estado_texto = serializers.CharField(source="get_estado_display", read_only=True)
    con_comprobante = serializers.BooleanField(read_only=True, default=False)
    conciliado = serializers.SerializerMethodField()
    salida_info = serializers.SerializerMethodField()
    creado_por_username = serializers.CharField(
        source="creado_por.username", read_only=True
    )
    creado_por_nombre = serializers.SerializerMethodField()
    autorizado_por_nombre = serializers.SerializerMethodField()
    anulado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = GastoDirecto
        fields = (
            "id",
            "folio",
            "tipo",
            "tipo_texto",
            "rubro",
            "rubro_codigo",
            "rubro_nombre",
            "centro",
            "centro_clave",
            "centro_nombre",
            "fecha",
            "monto",
            "medio",
            "medio_texto",
            "descripcion",
            "beneficiario",
            "rfc",
            "folio_fiscal",
            "folio_factura",
            "clave",
            "notas",
            "estado",
            "estado_texto",
            "con_comprobante",
            "comprobante_nombre",
            "salida",
            "conciliado",
            "salida_info",
            "creado_por",
            "creado_por_username",
            "creado_por_nombre",
            "autorizado_por",
            "autorizado_por_nombre",
            "autorizado_en",
            "motivo_anulacion",
            "anulado_por",
            "anulado_por_nombre",
            "anulado_en",
            "creado",
            "actualizado",
        )
        read_only_fields = (
            "folio",
            "estado",
            "comprobante_nombre",
            "salida",
            "creado_por",
            "autorizado_por",
            "autorizado_en",
            "motivo_anulacion",
            "anulado_por",
            "anulado_en",
            "creado",
            "actualizado",
        )

    def get_conciliado(self, obj: GastoDirecto) -> bool:
        """True si ya está ligado a una salida del banco."""
        return obj.salida_id is not None

    def get_salida_info(self, obj: GastoDirecto) -> dict | None:
        """Datos resumidos de la salida bancaria ligada."""
        if not obj.salida_id or not obj.salida:
            return None
        return {
            "id": obj.salida_id,
            "fecha": obj.salida.fecha.isoformat(),
            "monto": f"{obj.salida.monto:.2f}",
            "descripcion": obj.salida.descripcion,
        }

    def get_creado_por_nombre(self, obj: GastoDirecto) -> str:
        """Nombre de quien registró el gasto."""
        return _nombre(obj.creado_por)

    def get_autorizado_por_nombre(self, obj: GastoDirecto) -> str:
        """Nombre de quien autorizó el gasto."""
        return _nombre(obj.autorizado_por)

    def get_anulado_por_nombre(self, obj: GastoDirecto) -> str:
        """Nombre de quien anuló el gasto."""
        return _nombre(obj.anulado_por)

    def validate_folio_fiscal(self, valor: str) -> str:
        """Impide registrar dos gastos activos con el mismo UUID fiscal."""
        limpio = valor.strip().upper()
        if not limpio:
            return ""
        qs = GastoDirecto.objects.filter(
            estado__in=(GastoDirecto.Estado.PENDIENTE, GastoDirecto.Estado.AUTORIZADO),
            folio_fiscal__iexact=limpio,
        )
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                "Ya existe un gasto activo con este folio fiscal (UUID)."
            )
        return limpio


class ComprobantePdfSerializer(serializers.Serializer):
    """Valida que el comprobante sea un PDF real de hasta 10 MB."""

    archivo = serializers.FileField()

    def validate_archivo(self, archivo):
        """Comprueba tamaño máximo y cabecera ``%PDF-``."""
        if archivo.size > MAX_PDF_BYTES:
            raise serializers.ValidationError("El archivo PDF no debe pasar de 10 MB.")
        contenido = archivo.read()
        if not contenido.startswith(b"%PDF-"):
            raise serializers.ValidationError("El archivo debe ser un PDF válido.")
        base = os.path.basename(archivo.name or "comprobante.pdf")
        nombre = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "comprobante.pdf"
        if not nombre.lower().endswith(".pdf"):
            nombre = f"{nombre}.pdf"
        return contenido, nombre[:160]


class MotivoContableSerializer(serializers.Serializer):
    """Motivo obligatorio al anular un gasto o reabrir un cierre mensual."""

    motivo = serializers.CharField(max_length=300)

    def validate_motivo(self, valor: str) -> str:
        """No permite motivos vacíos."""
        limpio = valor.strip()
        if not limpio:
            raise serializers.ValidationError("Escribe el motivo.")
        return limpio


class ConciliarSalidaSerializer(serializers.Serializer):
    """ID de la salida bancaria a ligar con el gasto directo."""

    salida = serializers.IntegerField(min_value=1)


class ConciliarManualGastoSerializer(serializers.Serializer):
    """Conciliación manual de un gasto directo sin subir archivo del banco."""

    fecha = serializers.DateField(
        required=False, allow_null=True, validators=[_no_futura]
    )
    descripcion = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )


class ClasificarConceptoSerializer(serializers.Serializer):
    """Asigna un rubro de ingreso a un concepto de Pagos."""

    concepto = serializers.PrimaryKeyRelatedField(queryset=Concepto.objects.all())
    rubro = serializers.PrimaryKeyRelatedField(queryset=Rubro.objects.all())

    def validate_rubro(self, rubro: Rubro) -> Rubro:
        """Solo se permiten rubros de ingreso activos."""
        if rubro.tipo != Rubro.Tipo.INGRESO or not rubro.activo:
            raise serializers.ValidationError("Elige un rubro de ingreso activo.")
        return rubro


class ClasificarOrdenSerializer(serializers.Serializer):
    """Asigna rubro de egreso y centro de costo opcional a una orden de compra."""

    orden = serializers.PrimaryKeyRelatedField(
        queryset=Orden.objects.filter(Q(cancelada=None))
    )
    rubro = serializers.PrimaryKeyRelatedField(queryset=Rubro.objects.all())
    centro = serializers.PrimaryKeyRelatedField(
        queryset=CentroCosto.objects.filter(activo=True),
        required=False,
        allow_null=True,
    )
    notas = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default=""
    )

    def validate_rubro(self, rubro: Rubro) -> Rubro:
        """Solo se permiten rubros de egreso activos."""
        if rubro.tipo != Rubro.Tipo.EGRESO or not rubro.activo:
            raise serializers.ValidationError("Elige un rubro de egreso activo.")
        return rubro


class CierreMensualSerializer(serializers.ModelSerializer):
    """Instantánea de un cierre mensual contable."""

    estado_texto = serializers.CharField(source="get_estado_display", read_only=True)
    cerrado_por_nombre = serializers.SerializerMethodField()
    reabierto_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = CierreMensual
        fields = (
            "id",
            "anio",
            "mes",
            "estado",
            "estado_texto",
            "ingresos_registrados",
            "egresos_compras",
            "egresos_directos",
            "resultado_neto",
            "ingresos_banco",
            "egresos_banco",
            "pendientes_conciliar",
            "notas",
            "cerrado_por",
            "cerrado_por_nombre",
            "cerrado_en",
            "reabierto_por",
            "reabierto_por_nombre",
            "reabierto_en",
            "motivo_reapertura",
        )

    def get_cerrado_por_nombre(self, obj: CierreMensual) -> str:
        """Nombre de quien cerró el mes."""
        return _nombre(obj.cerrado_por)

    def get_reabierto_por_nombre(self, obj: CierreMensual) -> str:
        """Nombre de quien reabrió el mes."""
        return _nombre(obj.reabierto_por)


class CerrarMesSerializer(serializers.Serializer):
    """Año, mes y notas opcionales para cerrar un periodo contable."""

    anio = serializers.IntegerField(min_value=2020, max_value=2100)
    mes = serializers.IntegerField(min_value=1, max_value=12)
    notas = serializers.CharField(
        max_length=400, required=False, allow_blank=True, default=""
    )
