"""Serializadores de pagos."""

import re
from datetime import date
from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from compras.models import Salida
from constancias import foto as fotografia
from constancias.models import LARGO_CODIGO, Alumno, Documento, TipoDocumento
from constancias.padron import TAMANO_MAXIMO, _sin_acentos
from constancias.pdf import caracteres_no_imprimibles, texto_de
from constancias.periodos import SEMESTRE

from . import services
from .adeudos import MOTIVOS_PARA_QUITAR
from .conciliacion import ARCHIVOS_MANUALES
from .ficha import clabe_valida, cuenta_de_banco
from .models import (
    Adeudo,
    Concepto,
    CuentaDeBanco,
    Deposito,
    Ficha,
    Pago,
    ReciboOficial,
    Renglon,
    Tercero,
    TipoPersona,
)


def _imprimible(valor: str) -> str:
    if raros := caracteres_no_imprimibles(valor):
        msg = f"Quita estos caracteres, no salen en la ficha: {raros}"
        raise serializers.ValidationError(msg)
    return valor


class CuentaDeBancoSerializer(serializers.ModelSerializer):
    """La cuenta nueva y el código de la app de quien la cambia."""

    # Se copian del banco, y a veces vienen con espacios.
    numero = serializers.CharField(max_length=40)
    clabe = serializers.CharField(max_length=40)
    codigo = serializers.CharField(max_length=20)

    class Meta:
        model = CuentaDeBanco
        fields = ["beneficiario", "numero", "clabe", "codigo"]

    def validate_beneficiario(self, valor: str) -> str:
        """Solo caracteres que el PDF dibuja."""
        return _imprimible(valor)

    def validate_numero(self, valor: str) -> str:
        """Solo números, sin espacios."""
        valor = "".join(valor.split())
        if not re.fullmatch(r"[0-9]{10,11}", valor):
            msg = "El número de cuenta de Banorte lleva 10 dígitos."
            raise serializers.ValidationError(msg)
        return valor

    def validate_clabe(self, valor: str) -> str:
        """De Banorte, que es el banco que dice la ficha, y bien escrita."""
        valor = "".join(valor.split())
        if not clabe_valida(valor):
            msg = "Revisa la CLABE: son 18 dígitos y alguno está mal."
            raise serializers.ValidationError(msg)
        if not valor.startswith("072"):
            msg = "Esa CLABE no es de Banorte: las suyas empiezan con 072."
            raise serializers.ValidationError(msg)
        return valor


class ConceptoSerializer(serializers.ModelSerializer):
    """El catálogo: lo que se cobra y lo que se compra."""

    para = serializers.ListField(
        child=serializers.ChoiceField(TipoPersona),
        allow_empty=False,
        required=False,
        error_messages={"empty": "Elige a quién se le cobra."},
    )

    class Meta:
        model = Concepto
        fields = [
            "id", "clave", "nombre", "numero", "unidad", "precio",
            "es_inscripcion", "para", "en_linea", "en_cuenta", "cada_ciclo",
            "en_parcialidades", "se_entrega", "activo", "se_compra",
        ]  # fmt: skip

    def validate_nombre(self, valor: str) -> str:
        """Solo caracteres que el PDF dibuja."""
        return _imprimible(valor)

    def validate_numero(self, valor: str) -> str:
        """El nuestro: dos cosas no llevan el mismo."""
        otros = Concepto.objects.filter(numero__iexact=valor)
        if self.instance:
            otros = otros.exclude(pk=self.instance.pk)
        if valor and (otro := otros.first()):
            raise serializers.ValidationError(f"Ese número ya es de «{otro}».")
        return _imprimible(valor)

    def validate_unidad(self, valor: str) -> str:
        """Solo caracteres que el PDF dibuja."""
        return _imprimible(valor)

    def validate_clave(self, valor: int | None) -> int | None:
        """Va dentro de las referencias ya entregadas: no cambia."""
        clave = self.instance and self.instance.clave
        if clave and valor != clave:
            raise serializers.ValidationError("La clave de un concepto no se cambia.")
        return valor

    def validate(self, attrs):
        """Lo que se cobra lleva su clave y su precio."""
        queda = {
            campo: attrs.get(campo, getattr(self.instance, campo, sin))
            for campo, sin in (("activo", True), ("clave", None), ("precio", None))
        }
        faltan = [c for c in ("clave", "precio") if queda[c] is None]
        if queda["activo"] and faltan:
            msg = "Hace falta para poder cobrarlo."
            raise serializers.ValidationError(dict.fromkeys(faltan, msg))
        # Fuera de la cuenta no hay a dónde cargarla cada ciclo, ni saldo que llevar.
        if not attrs.get("en_cuenta", getattr(self.instance, "en_cuenta", False)):
            attrs["cada_ciclo"] = attrs["en_parcialidades"] = False
        else:  # lo que se debe se paga; no es algo que se le dé
            attrs["se_entrega"] = False
        if attrs.get("cada_ciclo", getattr(self.instance, "cada_ciclo", False)):
            attrs["en_parcialidades"] = False
        return attrs


class AlumnoSerializer(serializers.ModelSerializer):
    """De quién es la ficha; sin matrícula, es un cliente que no es alumno."""

    class Meta:
        model = Alumno
        fields = ["matricula", "nombre"]


class TerceroSerializer(serializers.ModelSerializer):
    """Un cliente que ya se registró."""

    class Meta:
        model = Tercero
        fields = ["id", "nombre"]


class DepositoSerializer(serializers.ModelSerializer):
    """El renglón del banco que comprueba un pago, y de qué archivo salió."""

    subido_por = serializers.StringRelatedField()
    conciliado_por = serializers.StringRelatedField()

    class Meta:
        model = Deposito
        fields = [
            "fecha", "descripcion", "archivo", "subido", "subido_por", "conciliado",
            "conciliado_por",
        ]  # fmt: skip


class ConciliadoSerializer(serializers.ModelSerializer):
    """Un depósito ya conciliado: de qué ficha es, qué fue o por qué se devolvió."""

    ficha = serializers.IntegerField(source="pago.ficha_id", default=None)
    alumno = serializers.CharField(source="pago.ficha.pagador.nombre", default="")
    conciliado_por = serializers.StringRelatedField()
    manual = serializers.SerializerMethodField()

    class Meta:
        model = Deposito
        fields = [
            "id", "fecha", "monto", "descripcion", "ficha", "alumno", "concepto",
            "apartado", "nota", "conciliado", "conciliado_por", "manual",
        ]  # fmt: skip

    def get_manual(self, deposito: Deposito) -> bool:
        """Indica si el depósito fue capturado o conciliado manualmente."""
        return deposito.archivo in ARCHIVOS_MANUALES


class RenglonSerializer(serializers.ModelSerializer):
    """Una cosa de las que cobra la ficha."""

    concepto = serializers.CharField(source="nombre")
    importe = serializers.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        model = Renglon
        fields = ["concepto", "cantidad", "precio", "importe", "en_parcialidades"]


class RenglonNuevoSerializer(serializers.Serializer):
    """Qué se cobra y cuántos; el precio es el del catálogo."""

    concepto = serializers.PrimaryKeyRelatedField(queryset=Concepto.objects.all())
    cantidad = serializers.IntegerField(min_value=1, max_value=999, default=1)


class ReciboSerializer(serializers.ModelSerializer):
    """El recibo oficial de un pago; su PDF se pide aparte."""

    con_pdf = serializers.BooleanField()
    guardado_por = serializers.StringRelatedField()

    class Meta:
        model = ReciboOficial
        fields = ["folio", "con_pdf", "guardado_por", "guardado"]


class PagoSerializer(serializers.ModelSerializer):
    """El depósito, quién lo confirmó y, si fue el caso, quién lo anuló."""

    deposito = DepositoSerializer(allow_null=True)
    recibo = ReciboSerializer(allow_null=True)
    confirmado_por = serializers.StringRelatedField()
    anulado_por = serializers.StringRelatedField()

    class Meta:
        model = Pago
        fields = [
            "id", "fecha", "monto", "clave", "motivo", "confirmado_por", "confirmado",
            "motivo_anulacion", "anulado_por", "anulado", "deposito", "recibo",
        ]  # fmt: skip


class PagoHechoSerializer(serializers.ModelSerializer):
    """Un renglón del historial del alumno."""

    referencia = serializers.CharField(source="ficha.referencia")
    concepto = serializers.CharField(source="ficha.concepto")
    conciliado = serializers.BooleanField()
    recibo = serializers.CharField(source="recibo.folio", default="")

    class Meta:
        model = Pago
        fields = [
            "ficha", "referencia", "concepto", "fecha", "monto", "clave", "conciliado",
            "recibo",
        ]  # fmt: skip


class DocumentoSerializer(serializers.ModelSerializer):
    """El documento que se entrega con la ficha."""

    nombre = serializers.CharField(source="nombre_de_tipo")

    class Meta:
        model = Documento
        fields = ["codigo", "folio", "nombre", "fecha", "cancelado", "recibo"]


class EnlaceSerializer(serializers.Serializer):
    """Cuál se entrega, por su código; nulo lo suelta."""

    documento = serializers.CharField(max_length=LARGO_CODIGO, allow_null=True)


class EntregarSerializer(serializers.Serializer):
    """Ya se le dio, y qué o cómo; o no, si se anotó por error."""

    entregada = serializers.BooleanField()
    nota = serializers.CharField(
        max_length=300, required=False, allow_blank=True, default=""
    )


class FichaSerializer(serializers.ModelSerializer):
    """Una ficha con sus pagos: el vigente y los anulados."""

    alumno = AlumnoSerializer(source="pagador")
    renglones = RenglonSerializer(many=True)
    concepto = serializers.CharField()
    creada_por = serializers.StringRelatedField()
    pagos = PagoSerializer(many=True)
    fotos = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    documento = DocumentoSerializer()
    por_entregar = serializers.ListField()
    entregada_por = serializers.StringRelatedField()

    class Meta:
        model = Ficha
        fields = [
            "id", "referencia", "codigo", "tipo", "alumno", "tercero", "concepto",
            "renglones", "monto", "creada", "vence", "avisada", "folio_ticket",
            "fecha_ticket", "rechazo", "situacion", "creada_por", "pagos", "fotos",
            "documento", "revisada", "objecion", "por_entregar", "entregada",
            "entregada_por", "nota_de_entrega",
        ]  # fmt: skip


def captura_de(ficha: Ficha) -> dict:
    """Lo que ya se sabe, en la forma en que lo recibe «Nuevo documento».

    Como ya está pagado, lleva el número de ficha en su recibo: así queda ligado a ella.
    """
    tipos = {
        _sin_acentos(t.nombre): t.pk
        for t in TipoDocumento.objects.filter(activo=True, para_empleados=False)
    }
    faltan = (tipos.get(_sin_acentos(nombre)) for nombre in ficha.por_entregar)
    alumno = ficha.alumno
    return {
        "alumno": {
            clave: getattr(alumno, clave)
            for clave in ("matricula", "nombre", "carrera", "plan")
        },
        # Si no se cobra con el nombre del documento, la persona lo elige.
        "tipo": next(filter(None, faltan), None),
        "campos": {},
        "foto": "",
        "estado_pago": Documento.Pago.PAGADO,
        "recibo": ficha.referencia,
        "observaciones": "",
    }


class CuentaSerializer(serializers.ModelSerializer):
    """Un alumno en la lista de adeudos: cuánto debe y de qué."""

    debe = serializers.DecimalField(max_digits=10, decimal_places=2, default=None)
    revisado = serializers.BooleanField()
    adeudos = serializers.StringRelatedField(source="por_cobrar", many=True)

    class Meta:
        model = Alumno
        fields = [
            "matricula", "nombre", "carrera", "semestre", "debe", "revisado", "adeudos",
        ]  # fmt: skip


class AbonoSerializer(serializers.ModelSerializer):
    """Un pago ya validado de un adeudo."""

    fecha = serializers.DateField(source="ficha.pago.fecha")
    monto = serializers.DecimalField(source="cubierto", max_digits=8, decimal_places=2)

    class Meta:
        model = Renglon
        fields = ["ficha", "fecha", "monto"]


class AdeudoSerializer(serializers.ModelSerializer):
    """Un renglón de la cuenta del alumno, y la ficha con que se paga."""

    nombre = serializers.SerializerMethodField()  # como sale en la bitácora
    concepto = serializers.StringRelatedField()
    semestre = serializers.SerializerMethodField()
    ficha = serializers.IntegerField(source="ficha.pk", default=None)
    pagado = serializers.DateField(source="ficha.pago.fecha", default=None)
    limite = serializers.DateField()
    saldo = serializers.DecimalField(max_digits=8, decimal_places=2)
    parcialidades = serializers.BooleanField(source="concepto.en_parcialidades")
    abonos = AbonoSerializer(many=True)
    cargado_por = serializers.StringRelatedField()
    cancelado_por = serializers.StringRelatedField()

    class Meta:
        model = Adeudo
        fields = [
            "id", "nombre", "concepto", "semestre", "detalle", "monto", "situacion",
            "ficha", "pagado", "limite", "saldo", "parcialidades", "abonos",
            "cargado", "cargado_por", "cancelado", "cancelado_por", "motivo",
        ]  # fmt: skip

    def get_nombre(self, adeudo) -> str:
        """De quién y qué."""
        return f"{adeudo.alumno.matricula}, {adeudo}"

    def get_semestre(self, adeudo) -> str:
        """Como se lee."""
        return texto_de(adeudo.semestre).lower()


class CobroSerializer(serializers.Serializer):
    """Qué se cobra y de qué ciclo."""

    concepto = serializers.PrimaryKeyRelatedField(
        queryset=Concepto.objects.filter(activo=True, en_cuenta=True)
    )
    semestre = serializers.RegexField(SEMESTRE)


class ConDetalleSerializer(CobroSerializer):
    """El cobro, y de qué es: la materia de un examen."""

    detalle = serializers.CharField(max_length=100, allow_blank=True, default="")

    def validate_detalle(self, valor: str) -> str:
        """Solo caracteres que el PDF dibuja."""
        return _imprimible(" ".join(valor.split()))


class AVariosSerializer(ConDetalleSerializer):
    """Lo mismo a los de una lista, siempre al precio del catálogo."""

    matriculas = serializers.CharField(max_length=30_000)


class DeshacerSerializer(serializers.Serializer):
    """Qué carga se deshace: la hora exacta en que se hizo."""

    cargado = serializers.DateTimeField()


class MatriculasSerializer(serializers.Serializer):
    """De quiénes se decide algo."""

    matriculas = serializers.ListField(
        child=serializers.CharField(max_length=20), allow_empty=False, max_length=5000
    )


class NuevoAdeudoSerializer(ConDetalleSerializer):
    """El cobro de un alumno; sin monto, el del catálogo."""

    matricula = serializers.SlugRelatedField(
        slug_field="matricula",
        queryset=Alumno.objects.all(),
        source="alumno",
        error_messages={"does_not_exist": "No hay ningún alumno con esa matrícula."},
    )
    monto = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=1, required=False
    )

    def validate(self, attrs):
        """El precio de hoy, si no se dice otro."""
        return {"monto": attrs["concepto"].precio, **attrs}


class PlazoSerializer(serializers.Serializer):
    """Cuántos días hay para pagar la cuota; con cero, estorba al día siguiente."""

    dias = serializers.IntegerField(min_value=0, max_value=180)


class CarreraSerializer(serializers.Serializer):
    """De qué carrera se sacan las hojas."""

    carrera = serializers.CharField(max_length=200)


class FichasSerializer(CarreraSerializer):
    """Y si salen también las de quien ya tiene la suya."""

    todas = serializers.BooleanField(default=False)


class QuitarSerializer(serializers.Serializer):
    """Por qué no lo debía."""

    motivo = serializers.ChoiceField(MOTIVOS_PARA_QUITAR)


class ElegidosSerializer(serializers.Serializer):
    """Qué adeudos se van a pagar y, si no es todo lo que falta, cuánto de cada uno."""

    adeudos = serializers.ListField(
        child=serializers.IntegerField(), allow_empty=False, max_length=200
    )
    montos = serializers.DictField(
        child=serializers.DecimalField(
            max_digits=8, decimal_places=2, min_value=Decimal("0.01")
        ),
        required=False,
    )


class NuevaFichaSerializer(serializers.Serializer):
    """Para quién, de qué y, si ya está hecho, el código de lo que se entrega.

    El precio sale del catálogo.
    """

    matricula = serializers.SlugRelatedField(
        slug_field="matricula",
        queryset=Alumno.objects.all(),
        source="alumno",
        required=False,
        error_messages={"does_not_exist": "No hay ningún alumno con esa matrícula."},
    )
    cliente = serializers.CharField(max_length=200, required=False)
    tipo = serializers.ChoiceField(TipoPersona)
    renglones = RenglonNuevoSerializer(many=True, allow_empty=False, max_length=15)
    documento = serializers.CharField(max_length=LARGO_CODIGO, required=False)

    def validate_cliente(self, valor: str) -> str:
        """Solo caracteres que el PDF dibuja."""
        return _imprimible(" ".join(valor.split()))

    def validate(self, attrs):
        """Con matrícula o con nombre, y solo lo que se le cobra a ese tipo."""
        tipo, con_matricula = attrs["tipo"], "alumno" in attrs
        ajeno = TipoPersona.EXTERNO if con_matricula else TipoPersona.ALUMNO
        if con_matricula == ("cliente" in attrs) or tipo == ajeno:
            msg = "Escribe su matrícula o, si no es alumno, su nombre."
            raise serializers.ValidationError({"matricula": msg})
        vistos, msg = set(), ""
        for concepto in (r["concepto"] for r in attrs["renglones"]):
            if not concepto.activo:
                msg = f"{concepto} ya no se cobra."
            elif tipo not in concepto.para:
                msg = f"{concepto} no se le cobra a un {tipo}."
            elif con_matricula and concepto.en_cuenta:
                msg = f"{concepto} se carga en su cuenta: hazle la ficha en Adeudos."
            elif concepto in vistos:
                msg = f"{concepto} está dos veces: mejor sube la cantidad."
            vistos.add(concepto)
        if msg:
            raise serializers.ValidationError({"renglones": msg})
        return attrs


class FolioField(serializers.RegexField):
    """Folio o clave de rastreo, escrito siempre igual: sin espacios y en mayúsculas.

    Así se nota si el mismo depósito ya se usó.
    """

    def __init__(self, **opciones):
        mensajes = {"invalid": "Escribe solo letras, números y guiones."}
        super().__init__(r"^[0-9A-Za-z -]{1,40}\Z", error_messages=mensajes, **opciones)

    def to_internal_value(self, data):
        """Lo deja en su forma única."""
        return super().to_internal_value(data).replace(" ", "").upper()


def _no_futura(fecha: date) -> None:
    """Nadie paga mañana."""
    if fecha > timezone.localdate():
        raise serializers.ValidationError("La fecha no puede ser futura.")


class AvisoSerializer(serializers.Serializer):
    """Si el alumno avisó que ya transfirió, y su clave de rastreo si la trae.

    ``false`` quita el aviso.
    """

    avisada = serializers.BooleanField()
    folio = FolioField(required=False)


class FotoField(serializers.CharField):
    """Una cara del ticket: llega como ``data:image/…;base64,…`` y sale en bytes."""

    def __init__(self, **opciones):
        super().__init__(max_length=fotografia.FOTO_MAX_TEXTO, **opciones)

    def run_validation(self, data=serializers.empty):
        """De verdad es una imagen; se guarda completa y sin metadatos."""
        try:
            return fotografia.ticket(super().run_validation(data))
        except fotografia.FotoInvalidaError as error:
            raise serializers.ValidationError(str(error)) from error


class FotoSerializer(serializers.Serializer):
    """La foto que sube el personal."""

    foto = FotoField()


class AvisoPublicoSerializer(serializers.ModelSerializer):
    """Lo que ve el alumno con el código de su ficha: nada de su persona."""

    concepto = serializers.CharField()
    documento = serializers.SerializerMethodField()
    recibo = serializers.SerializerMethodField()
    cuenta = serializers.SerializerMethodField()
    por_entregar = serializers.ListField()

    class Meta:
        model = Ficha
        fields = [
            "referencia", "concepto", "monto", "vence", "avisada", "situacion",
            "documento", "rechazo", "recibo", "revisada", "objecion", "cuenta",
            "por_entregar",
        ]  # fmt: skip

    def get_documento(self, ficha) -> dict | None:
        """Qué va a recibir y si ya lo puede descargar."""
        documento = ficha.documento
        if documento is None or documento.cancelado:
            return None
        listo = ficha.descargable is not None
        return {"nombre": documento.nombre_de_tipo, "listo": listo}

    def get_recibo(self, ficha) -> bool:
        """Si ya puede descargar su recibo oficial."""
        return services.recibos_de(ficha).filter(pdf__isnull=False).exists()

    def get_cuenta(self, ficha) -> dict | None:
        """Datos bancarios para transferir mientras la ficha siga por pagar."""
        return cuenta_de_banco() if ficha.situacion == "por_pagar" else None


class AvisoAlumnoSerializer(serializers.Serializer):
    """Por SPEI, su clave de rastreo; con ticket, su folio y sus caras.

    Banorte no captura la referencia: sin ese dato, dos pagos iguales no se distinguen.
    """

    forma = serializers.ChoiceField(["spei", "ticket"])
    folio = FolioField()
    fecha = serializers.DateField(validators=[_no_futura])
    fotos = serializers.ListField(child=FotoField(), required=False, max_length=2)

    def validate(self, datos):
        """Sin foto no se puede validar un ticket."""
        if datos.pop("forma") == "spei":
            return {"folio": datos["folio"], "fecha": datos["fecha"]}
        if not datos.get("fotos"):
            msg = "Hace falta para revisar tu ticket."
            raise serializers.ValidationError({"fotos": msg})
        return datos


class RevisionSerializer(serializers.Serializer):
    """Qué está mal; vacío si todo está bien."""

    objecion = serializers.CharField(max_length=300, allow_blank=True)


class ConfirmarSerializer(serializers.Serializer):
    """Lo que dice el ticket o el comprobante de la transferencia."""

    clave = FolioField()
    fecha = serializers.DateField(validators=[_no_futura])
    monto = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=Decimal("0.01")
    )
    motivo = serializers.CharField(max_length=300, allow_blank=True, default="")


class LoteSerializer(serializers.Serializer):
    """Los pagos que se validan juntos; cada uno se revisa por separado."""

    pagos = serializers.ListField(
        child=serializers.DictField(), allow_empty=False, max_length=50
    )


class DepositadoSerializer(serializers.Serializer):
    """Con qué folio y qué día se depositó."""

    clave = FolioField()
    fecha = serializers.DateField(validators=[_no_futura])


class UnoDelLoteSerializer(DepositadoSerializer):
    """Se depositó justo lo de la ficha: si no, se valida abriéndola."""

    ficha = serializers.PrimaryKeyRelatedField(queryset=Ficha.objects.all())


class GuardarReciboSerializer(serializers.Serializer):
    """El número del recibo oficial y, si se tiene, su PDF."""

    folio = serializers.CharField(max_length=40)
    pdf = serializers.FileField(required=False)

    def validate_pdf(self, archivo) -> bytes:
        """De verdad es un PDF, y cabe."""
        if archivo.size > TAMANO_MAXIMO:
            raise serializers.ValidationError("El PDF pesa más de 5 MB.")
        contenido = archivo.read()
        if not contenido.startswith(b"%PDF-"):
            raise serializers.ValidationError("Ese archivo no es un PDF.")
        return contenido


class RechazarSerializer(serializers.Serializer):
    """Por qué no se acepta el aviso. Lo lee el alumno."""

    motivo = serializers.CharField(max_length=300)


class AnularSerializer(serializers.Serializer):
    """Qué confirmación se anula y por qué."""

    pago = serializers.IntegerField()
    motivo = serializers.CharField(max_length=300)


class ConciliarSerializer(serializers.Serializer):
    """De qué ficha es (y por qué se acepta, si no cuadra), o qué fue."""

    ficha = serializers.PrimaryKeyRelatedField(
        queryset=Ficha.objects.all(), required=False
    )
    motivo = serializers.CharField(max_length=300, required=False, allow_blank=True)
    concepto = serializers.CharField(max_length=200, required=False)

    def validate(self, attrs):
        """Una de las dos cosas."""
        if ("ficha" in attrs) == ("concepto" in attrs):
            raise serializers.ValidationError("Di de qué ficha es o qué fue.")
        return attrs


class RegistrarDepositoManualSerializer(serializers.Serializer):
    """Depósito del banco capturado a mano sin subir archivo Excel/CSV."""

    fecha = serializers.DateField(validators=[_no_futura])
    monto = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01")
    )
    descripcion = serializers.CharField(max_length=500)

    def validate_descripcion(self, valor: str) -> str:
        """Exige una referencia o descripción no vacía."""
        limpio = valor.strip()
        if not limpio:
            raise serializers.ValidationError("Escribe la referencia o descripción.")
        return limpio


class ConciliarManualDepositoSerializer(serializers.Serializer):
    """Concilia directamente un pago ya validado sin archivo previo del banco."""

    ficha = serializers.PrimaryKeyRelatedField(queryset=Ficha.objects.all())
    fecha = serializers.DateField(
        required=False, allow_null=True, validators=[_no_futura]
    )
    descripcion = serializers.CharField(
        max_length=500, required=False, allow_blank=True, default=""
    )


class ApartarSerializer(serializers.Serializer):
    """No se sabe de quién es, o hay que devolverlo y entonces se dice a quién."""

    como = serializers.ChoiceField(Deposito.Apartado)
    nota = serializers.CharField(max_length=300, allow_blank=True, default="")

    def validate(self, attrs):
        """Sin saber a quién y por qué no se regresa dinero."""
        if attrs["como"] == Deposito.Apartado.POR_DEVOLVER and not attrs["nota"]:
            raise serializers.ValidationError({"nota": "Escribe a quién y por qué."})
        return attrs


class DevolverSerializer(serializers.Serializer):
    """Con qué salida del banco se regresó."""

    salida = serializers.PrimaryKeyRelatedField(queryset=Salida.objects.all())
