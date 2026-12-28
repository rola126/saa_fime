"""Lo que se manda y se recibe de las órdenes y los proveedores."""

from django.core.exceptions import ObjectDoesNotExist
from rest_framework import serializers

from constancias import foto
from constancias.serializers import _imprimible
from pagos.conciliacion import ARCHIVOS_MANUALES
from pagos.models import Tercero
from pagos.serializers import FotoField, _no_futura

from . import cfdi
from .conciliacion import juntar
from .models import (
    CENTAVO,
    Egreso,
    Factura,
    Foto,
    Orden,
    Recepcion,
    Recibido,
    Renglon,
    Requerido,
    Requisicion,
    Salida,
)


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


class _PedidoSerializer(serializers.ModelSerializer):
    """Quién lo pidió y para qué: con eso se decide si se autoriza."""

    folio = serializers.CharField()
    pidio = serializers.StringRelatedField(source="creada_por")

    class Meta:
        model = Requisicion
        fields = ["id", "folio", "pidio", "motivo"]


class RenglonSerializer(serializers.ModelSerializer):
    """Una cosa de las que se piden."""

    nombre = _Texto(max_length=120)
    numero = _Texto(max_length=40, allow_blank=True, default="")
    numero_proveedor = _Texto(max_length=40, allow_blank=True, default="")
    unidad = _Texto(max_length=20, allow_blank=True, default="")
    cantidad = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=CENTAVO
    )
    costo = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=CENTAVO)
    requerido = serializers.PrimaryKeyRelatedField(
        queryset=Requerido.objects.all(), allow_null=True, default=None
    )
    pedido = _PedidoSerializer(source="requerido.requisicion", read_only=True)
    importe = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    recibido = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta:
        model = Renglon
        fields = [
            "id", "nombre", "numero", "numero_proveedor", "unidad", "cantidad", "costo",
            "requerido", "pedido", "importe", "recibido",
        ]  # fmt: skip


class CompradoSerializer(serializers.ModelSerializer):
    """Cómo se le compró algo a un proveedor la última vez."""

    proveedor = serializers.CharField(source="orden.proveedor.nombre")
    fecha = serializers.DateTimeField(source="orden.creada")

    class Meta:
        model = Renglon
        fields = ["producto", "proveedor", "numero_proveedor", "costo", "fecha"]


class RecibidoSerializer(serializers.ModelSerializer):
    """Cuánto llegó de un renglón."""

    nombre = serializers.CharField(source="renglon.nombre")
    unidad = serializers.CharField(source="renglon.unidad")

    class Meta:
        model = Recibido
        fields = ["nombre", "unidad", "cantidad"]


class RecepcionSerializer(serializers.ModelSerializer):
    """Una entrega del proveedor."""

    recibio = serializers.StringRelatedField()
    recibidos = RecibidoSerializer(many=True)
    fotos = serializers.PrimaryKeyRelatedField(many=True, read_only=True)

    class Meta:
        model = Recepcion
        fields = [
            "id", "fecha", "remision", "notas", "recibio", "creada", "recibidos",
            "fotos",
        ]  # fmt: skip


class EgresoSerializer(serializers.ModelSerializer):
    """Un pago al proveedor; su comprobante se pide aparte."""

    pagado_por = serializers.StringRelatedField()
    anulado_por = serializers.StringRelatedField()
    en_banco = serializers.DateField(source="salida.fecha", default=None)
    espera_complemento = serializers.BooleanField()

    class Meta:
        model = Egreso
        exclude = ["orden", "factura", "archivo", "salida"]


class FacturaSerializer(serializers.ModelSerializer):
    """Una factura del proveedor y lo que se ha pagado; sus archivos se piden aparte."""

    saldo = serializers.DecimalField(max_digits=12, decimal_places=2)
    guardada_por = serializers.StringRelatedField()
    verificada_por = serializers.StringRelatedField()
    anulado_por = serializers.StringRelatedField()
    pagos = EgresoSerializer(many=True)

    class Meta:
        model = Factura
        exclude = ["orden", "archivo", "xml", "vigencia"]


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
    cambiada_por = serializers.StringRelatedField()
    autorizada_por = serializers.StringRelatedField()
    pedida_por = serializers.StringRelatedField()
    recepciones = RecepcionSerializer(many=True)
    facturas = FacturaSerializer(many=True)
    pagos_sin_factura = EgresoSerializer(many=True)
    por_facturar = serializers.DecimalField(max_digits=18, decimal_places=2)
    cuenta = serializers.CharField()
    valor_recibido = serializers.DecimalField(max_digits=18, decimal_places=2)
    facturado = serializers.DecimalField(max_digits=18, decimal_places=2)
    pagado = serializers.DecimalField(max_digits=18, decimal_places=2)
    cancelada_por = serializers.StringRelatedField()

    class Meta:
        model = Orden
        fields = [
            "id", "folio", "proveedor", "renglones", "iva", "subtotal", "monto_iva",
            "total", "notas", "situacion", "cambiada", "cambiada_por", "creada",
            "creada_por", "autorizada", "autorizada_por", "pedida", "pedida_por",
            "medio", "pedido_proveedor", "recibida", "recepciones", "cancelada",
            "cancelada_por", "motivo", "facturas", "cuenta", "valor_recibido",
            "facturado", "pagado", "pagos_sin_factura", "por_facturar",
        ]  # fmt: skip


class AutorizarSerializer(serializers.Serializer):
    """Cuál versión vio quien la autoriza."""

    cambiada = serializers.DateTimeField()


class PedirSerializer(serializers.ModelSerializer):
    """Qué día y cómo se le pidió, y el número que le puso el proveedor."""

    fecha = serializers.DateField()
    medio = serializers.ChoiceField(Orden.Medio)
    pedido_proveedor = _Texto(max_length=40, allow_blank=True, default="")

    class Meta:
        model = Orden
        fields = ["fecha", "medio", "pedido_proveedor"]


class LlegoSerializer(serializers.Serializer):
    """Cuánto llegó de un renglón; cero si nada."""

    id = serializers.IntegerField()
    cantidad = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=0)


class RecibirSerializer(serializers.Serializer):
    """Una entrega: qué llegó, qué día y con qué papel."""

    renglones = LlegoSerializer(many=True, max_length=40)
    fecha = serializers.DateField()
    remision = _Texto(max_length=40, allow_blank=True, default="")
    notas = _Texto(max_length=300, allow_blank=True, default="")
    cerrar = serializers.BooleanField(default=False)
    fotos = serializers.ListField(
        child=FotoField(), max_length=Foto.MAXIMO, default=list
    )


class RecibirLoPedidoSerializer(RecibirSerializer):
    """Lo mismo, de quien lo pidió: dice de cuál orden, y no la cierra."""

    orden = serializers.IntegerField(min_value=1)
    cerrar = None


class EnOrdenSerializer(serializers.ModelSerializer):
    """Cómo se está comprando algo que se pidió; sin costos."""

    folio = serializers.CharField(source="orden.folio")
    proveedor = serializers.CharField(source="orden.proveedor.nombre")
    recibido = serializers.DecimalField(max_digits=16, decimal_places=2)

    class Meta:
        model = Renglon
        fields = [
            "id", "orden", "folio", "proveedor", "nombre", "unidad", "cantidad",
            "recibido",
        ]  # fmt: skip


class RequeridoSerializer(serializers.ModelSerializer):
    """Una de las cosas que se necesitan, y en qué va."""

    nombre = _Texto(max_length=120)
    unidad = _Texto(max_length=20, allow_blank=True, default="")
    cantidad = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=CENTAVO
    )
    situacion = serializers.CharField(read_only=True)
    comprado = EnOrdenSerializer(read_only=True)
    descarto = serializers.StringRelatedField()

    class Meta:
        model = Requerido
        fields = [
            "id", "nombre", "unidad", "cantidad", "situacion", "comprado", "motivo",
            "descarto", "descartado",
        ]  # fmt: skip
        read_only_fields = ["motivo", "descartado"]


class RequisicionSerializer(serializers.ModelSerializer):
    """La solicitud de compra: para qué, y qué."""

    folio = serializers.CharField(read_only=True)
    motivo = _Texto(max_length=300)
    renglones = RequeridoSerializer(many=True, allow_empty=False, max_length=40)
    situacion = serializers.CharField(read_only=True)
    creada_por = serializers.StringRelatedField()

    class Meta:
        model = Requisicion
        fields = [
            "id", "folio", "motivo", "renglones", "situacion", "creada", "creada_por",
        ]  # fmt: skip
        read_only_fields = ["creada"]


class CancelarSerializer(serializers.Serializer):
    """Por qué ya no se compra."""

    motivo = serializers.CharField(max_length=300)


class EvidenciaField(serializers.FileField):
    """Un PDF, o la foto del papel; sale en bytes, listo para guardar."""

    MAXIMO = 7 * 1024 * 1024  # el servidor web recibe hasta 8 en total

    def to_internal_value(self, data) -> bytes:
        """De verdad es lo que dice ser, y cabe."""
        archivo = super().to_internal_value(data)
        if archivo.size > self.MAXIMO:
            raise serializers.ValidationError("Pesa más de 7 MB.")
        contenido = archivo.read()
        if contenido.startswith(b"%PDF-"):
            return contenido
        try:
            return foto.completa(contenido)
        except foto.FotoInvalidaError as error:
            msg = "Tiene que ser un PDF, o una foto JPG o PNG que se lea bien."
            raise serializers.ValidationError(msg) from error


class CfdiField(serializers.FileField):
    """El XML que manda el proveedor; sale ya leído."""

    MAXIMO = 512 * 1024

    def __init__(self, leer, **kwargs):
        self.leer = leer
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        """De verdad es lo que dice ser."""
        archivo = super().to_internal_value(data)
        if archivo.size > self.MAXIMO:
            raise serializers.ValidationError("Pesa demasiado para ser un XML.")
        try:
            return self.leer(archivo.read())
        except cfdi.CfdiInvalidoError as error:
            raise serializers.ValidationError(str(error)) from error


class FacturarSerializer(serializers.Serializer):
    """La factura del proveedor: del XML salen su folio, su fecha y su total."""

    xml = CfdiField(cfdi.leer)
    archivo = EvidenciaField()


class VerificarSerializer(serializers.Serializer):
    """Lo que contestó el SAT de una de sus facturas."""

    factura = serializers.IntegerField()
    archivo = EvidenciaField()


class ComplementarSerializer(serializers.Serializer):
    """El complemento de pago: del XML sale de qué facturas es y cuánto se pagó."""

    xml = CfdiField(cfdi.leer_complemento)
    archivo = EvidenciaField()


class PagarSerializer(serializers.Serializer):
    """Cuánto se pagó, cómo y su comprobante; sin factura, si todavía no llega."""

    factura = serializers.IntegerField(default=None)
    fecha = serializers.DateField()
    monto = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=CENTAVO)
    medio = serializers.ChoiceField(Egreso.Medio)
    clave = _Texto(max_length=40)  # con ella se encuentra en el banco
    motivo = _Texto(max_length=300, allow_blank=True, default="")
    archivo = EvidenciaField()


class AnularSerializer(CancelarSerializer):
    """Cuál se anula, y por qué."""

    id = serializers.IntegerField()


class ConciliarSerializer(serializers.Serializer):
    """Con qué pago; si con él se pagaron varias facturas, basta uno."""

    pago = serializers.PrimaryKeyRelatedField(queryset=Egreso.objects.all())


class RegistrarSalidaManualSerializer(serializers.Serializer):
    """Salida del banco capturada a mano sin subir archivo Excel/CSV."""

    fecha = serializers.DateField(validators=[_no_futura])
    monto = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=CENTAVO)
    descripcion = _Texto(max_length=500)

    def validate_descripcion(self, valor: str) -> str:
        """Exige una referencia o descripción no vacía."""
        if not valor:
            raise serializers.ValidationError("Escribe la referencia o descripción.")
        return valor


class ConciliarManualSalidaSerializer(serializers.Serializer):
    """Concilia directamente un pago registrado en Compras sin subir archivo."""

    pago = serializers.PrimaryKeyRelatedField(queryset=Egreso.objects.all())
    fecha = serializers.DateField(
        required=False, allow_null=True, validators=[_no_futura]
    )
    descripcion = _Texto(max_length=500, required=False, allow_blank=True, default="")


class SalidaSerializer(serializers.ModelSerializer):
    """Lo que salió de la cuenta y, si ya se concilió, a quién se le pagó."""

    conciliado_por = serializers.StringRelatedField()
    pago = serializers.SerializerMethodField()
    # A quién y por qué, si con ella se regresó un depósito.
    devuelve = serializers.CharField(source="devuelve.nota", default="")
    gasto = serializers.SerializerMethodField()
    manual = serializers.SerializerMethodField()

    class Meta:
        model = Salida
        fields = [
            "id", "fecha", "monto", "descripcion", "pago", "devuelve", "gasto",
            "conciliado_por", "manual",
        ]  # fmt: skip

    def get_pago(self, salida) -> dict | None:
        """Como lo ve el banco: uno solo, aunque pague varias facturas."""
        return next(iter(juntar(salida.pagos.all())), None)

    def get_gasto(self, salida) -> str:
        """Gasto directo ligado a esta salida, si no es de Compras ni devolución."""
        try:
            gasto = salida.gasto_directo
        except ObjectDoesNotExist:
            return ""
        return f"{gasto.folio}: {gasto.descripcion}"

    def get_manual(self, salida) -> bool:
        """Indica si la salida fue capturada o conciliada manualmente."""
        return salida.archivo in ARCHIVOS_MANUALES
