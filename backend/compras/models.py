"""Lo que se pide comprar, las órdenes que salen de ahí y lo que lleva cada una.

Los productos y servicios están en ``pagos.Concepto`` y los proveedores en
``pagos.Tercero``: son los mismos que se venden y los mismos clientes, como en Dolibarr.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models
from django.db.models import Exists, F, OuterRef, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from pagos.models import Concepto, Deposito, MovimientoDelBanco, Tercero

CENTAVO = Decimal("0.01")
USUARIO = {
    "to": settings.AUTH_USER_MODEL,
    "on_delete": models.PROTECT,
    "related_name": "+",
}


# El IVA de cada factura se redondea aparte: por centavos no se detiene nada.
HOLGURA = Decimal(1)


def al_centavo(monto: Decimal) -> Decimal:
    """Como se redondea en una factura."""
    return monto.quantize(CENTAVO, ROUND_HALF_UP)


class OrdenQuerySet(models.QuerySet):
    """Las busca según en qué van; lo último que les pasó es lo que cuenta."""

    def en(self, situacion: str):
        """Con otra cosa, todas."""
        facturas = Factura.objects.filter(orden=OuterRef("pk"), anulado=None)
        pagado = Coalesce(
            Sum("pagos__monto", filter=Q(pagos__anulado=None)), Decimal(0)
        )
        con_factura = Exists(facturas)
        pago_solo = Exists(
            Egreso.objects.filter(orden=OuterRef("pk"), factura=None, anulado=None)
        )
        debe = Exists(facturas.annotate(van=pagado).filter(van__lt=F("total")))
        viva, llego = Q(cancelada=None), Q(recibida__isnull=False)
        sin_complemento = Egreso.objects.filter(
            factura__orden=OuterRef("pk"),
            factura__metodo="PPD",
            anulado=None,
            complemento=None,
        )
        # shortcut: con una factura basta; avisar si falta otra, si facturan en partes.
        filtros = {
            "por_autorizar": [viva, Q(autorizada=None)],
            "por_pedir": [viva, Q(autorizada__isnull=False, pedida=None)],
            "por_recibir": [viva, Q(pedida__isnull=False, recibida=None)],
            "sin_factura": [pago_solo | (llego & ~con_factura)],
            "sin_vigencia": [Exists(facturas.filter(verificada=None))],
            "por_pagar": [debe],
            "sin_complemento": [Exists(sin_complemento)],
            "pagada": [llego, con_factura, ~debe, ~pago_solo],
            "cancelada": [~viva],
        }
        return self.filter(*filtros.get(situacion, []))


class Orden(models.Model):
    """Lo que se le pide a un proveedor; no se compra hasta que alguien la autoriza."""

    class Iva(models.IntegerChoices):
        """Se suma al final, sobre todo lo de la orden."""

        GENERAL = 16, "16 %"
        FRONTERA = 8, "8 %"
        SIN_IVA = 0, "Sin IVA"

    class Medio(models.TextChoices):
        """Cómo se le hizo llegar al proveedor."""

        CORREO = "correo", "Por correo"
        WHATSAPP = "whatsapp", "Por WhatsApp"
        TELEFONO = "telefono", "Por teléfono"
        EN_PERSONA = "en_persona", "En persona"
        EN_LINEA = "en_linea", "En su página"

    proveedor = models.ForeignKey(
        Tercero, on_delete=models.PROTECT, related_name="ordenes"
    )
    iva = models.PositiveSmallIntegerField(choices=Iva.choices, default=Iva.GENERAL)
    notas = models.CharField(max_length=500, blank=True)
    creada = models.DateTimeField(default=timezone.now)
    creada_por = models.ForeignKey(**USUARIO)
    # Con ella se sabe si cambió mientras alguien la veía para autorizarla.
    cambiada = models.DateTimeField(auto_now=True)
    cambiada_por = models.ForeignKey(**USUARIO, null=True)
    autorizada = models.DateTimeField(null=True)
    autorizada_por = models.ForeignKey(**USUARIO, null=True)
    pedida = models.DateField(null=True)
    pedida_por = models.ForeignKey(**USUARIO, null=True)
    medio = models.CharField(max_length=10, choices=Medio.choices, blank=True)
    # El que le pone el proveedor, para hablar con él del mismo pedido.
    pedido_proveedor = models.CharField(max_length=40, blank=True)
    recibida = models.DateField(null=True)  # cuando ya no falta nada por llegar
    cancelada = models.DateTimeField(null=True)
    cancelada_por = models.ForeignKey(**USUARIO, null=True)
    motivo = models.CharField("por qué se canceló", max_length=300, blank=True)

    objects = OrdenQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]
        verbose_name_plural = "órdenes"

    def __str__(self):
        return f"{self.folio} {self.proveedor}"

    @property
    def folio(self) -> str:
        """Número con el que se le nombra: ``OC-0001``."""
        return f"OC-{self.pk:04d}"

    @property
    def situacion(self) -> str:
        """En qué va; ``parcial`` es que ya llegó algo y falta lo demás."""
        if self.cancelada:
            return "cancelada"
        if self.recibida:
            return "recibida"
        if self.recepciones.all():
            return "parcial"
        if self.pedida:
            return "pedida"
        return "autorizada" if self.autorizada else "por_autorizar"

    @property
    def subtotal(self) -> Decimal:
        """Lo que suman sus renglones, sin IVA."""
        return sum((r.importe for r in self.renglones.all()), Decimal("0.00"))

    def _iva_de(self, monto: Decimal) -> Decimal:
        return al_centavo(monto * self.iva / 100)

    @property
    def monto_iva(self) -> Decimal:
        """El IVA de toda la orden."""
        return self._iva_de(self.subtotal)

    @property
    def total(self) -> Decimal:
        """Hasta aquí vale la autorización, para pedirla y para pagarla."""
        return self.subtotal + self.monto_iva

    @property
    def valor_recibido(self) -> Decimal:
        """Cuánto vale lo que ya llegó, con su IVA."""
        llego = (al_centavo(r.recibido * r.costo) for r in self.renglones.all())
        subtotal = sum(llego, Decimal("0.00"))
        return subtotal + self._iva_de(subtotal)

    @property
    def vigentes(self) -> list["Factura"]:
        """Sus facturas, sin las anuladas."""
        return [f for f in self.facturas.all() if not f.anulado]

    @property
    def facturado(self) -> Decimal:
        """Lo que suman sus facturas."""
        return sum((f.total for f in self.vigentes), Decimal("0.00"))

    @property
    def pagado(self) -> Decimal:
        """Lo que ya se le pagó al proveedor, con factura o antes de tenerla."""
        vigentes = (p.monto for p in self.pagos.all() if not p.anulado)
        return sum(vigentes, Decimal("0.00"))

    @property
    def pagos_sin_factura(self) -> list["Egreso"]:
        """Lo que se pagó antes de que llegara; al guardarla, se ligan."""
        return [p for p in self.pagos.all() if not p.factura_id]

    @property
    def por_facturar(self) -> Decimal:
        """Lo autorizado que no tiene factura ni se ha pagado sin ella."""
        solos = (p.monto for p in self.pagos_sin_factura if not p.anulado)
        return self.total - self.facturado - sum(solos, Decimal("0.00"))

    @property
    def cuenta(self) -> str:
        """En qué va su pago, que no siempre espera a que llegue todo."""
        if not self.vigentes or any(not p.anulado for p in self.pagos_sin_factura):
            return "sin_factura"
        return "por_pagar" if self.pagado < self.facturado else "pagada"


class RequisicionQuerySet(models.QuerySet):
    """Las busca según en qué van; dice lo mismo que ``Requisicion.situacion``."""

    def en(self, situacion: str):
        """Con otra cosa, todas."""
        suyos = Requerido.objects.filter(requisicion=OuterRef("pk"))
        vivos = Renglon.objects.filter(orden__cancelada=None)
        falta = Exists(
            suyos.filter(~Exists(vivos.filter(requerido=OuterRef("pk"))), motivo="")
        )
        llego = Coalesce(Sum("recibidos__cantidad"), Decimal(0))
        en_camino = Exists(
            vivos.filter(orden__recibida=None, requerido__requisicion=OuterRef("pk"))
            .annotate(llego=llego)
            .filter(llego__lt=F("cantidad"))
        )
        filtros = {
            "por_atender": [falta],
            "en_compra": [~falta, en_camino],
            "terminada": [~falta, ~en_camino],
        }
        return self.filter(*filtros.get(situacion, []))


class Requisicion(models.Model):
    """Una solicitud de compra: qué necesita alguien y para qué. No lleva costos."""

    motivo = models.CharField("para qué se necesita", max_length=300)
    creada = models.DateTimeField(default=timezone.now)
    creada_por = models.ForeignKey(**USUARIO)

    objects = RequisicionQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]
        verbose_name_plural = "requisiciones"

    def __str__(self):
        return self.folio

    @property
    def folio(self) -> str:
        """Número con el que se le nombra: ``SC-0001``."""
        return f"SC-{self.pk:04d}"

    @property
    def situacion(self) -> str:
        """Lo más atrasado de lo que lleva es lo que cuenta."""
        van = {r.situacion for r in self.renglones.all()}
        if "por_atender" in van:
            return "por_atender"
        if van <= {"recibida", "descartada"}:
            return "terminada" if "recibida" in van else "descartada"
        return "en_compra"


class Requerido(models.Model):
    """Una de las cosas que se necesitan; va en una sola orden a la vez."""

    requisicion = models.ForeignKey(
        Requisicion, on_delete=models.CASCADE, related_name="renglones"
    )
    nombre = models.CharField(max_length=120)
    unidad = models.CharField(max_length=20, blank=True)
    cantidad = models.DecimalField(max_digits=8, decimal_places=2)
    # Si no se va a comprar: por qué, quién lo decidió y cuándo.
    motivo = models.CharField(max_length=300, blank=True)
    descarto = models.ForeignKey(**USUARIO, null=True)
    descartado = models.DateTimeField(null=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.cantidad} × {self.nombre}"  # noqa: RUF001

    @property
    def comprado(self) -> "Renglon | None":
        """En qué orden va; si esa se cancela, vuelve a faltar."""
        vivos = (r for r in self.comprados.all() if not r.orden.cancelada)
        return next(vivos, None)

    @property
    def situacion(self) -> str:
        """En qué va, solo esto."""
        if comprado := self.comprado:
            return comprado.situacion
        return "descartada" if self.motivo else "por_atender"


class Renglon(models.Model):
    """Una cosa de las que se piden, con su costo sin IVA."""

    orden = models.ForeignKey(Orden, on_delete=models.CASCADE, related_name="renglones")
    # Lo que alguien pidió y aquí se compra; vacío si nadie lo pidió en el sistema.
    requerido = models.ForeignKey(
        Requerido, on_delete=models.PROTECT, null=True, related_name="comprados"
    )
    producto = models.ForeignKey(Concepto, on_delete=models.PROTECT, related_name="+")
    # Copias: si el catálogo cambia, lo ya autorizado dice lo mismo.
    nombre = models.CharField(max_length=120)
    numero = models.CharField("número de parte", max_length=40, blank=True)
    numero_proveedor = models.CharField(
        "número de parte del proveedor", max_length=40, blank=True
    )
    unidad = models.CharField(max_length=20, blank=True)
    cantidad = models.DecimalField(max_digits=8, decimal_places=2)
    costo = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.cantidad} × {self.nombre}"  # noqa: RUF001

    @property
    def importe(self) -> Decimal:
        """Lo que suma a la orden."""
        return al_centavo(self.cantidad * self.costo)

    @property
    def recibido(self) -> Decimal:
        """Cuánto ha llegado, en todas sus entregas."""
        return sum((r.cantidad for r in self.recibidos.all()), Decimal("0.00"))

    @property
    def situacion(self) -> str:
        """Como la de su orden, pero contando solo lo que ha llegado de esto."""
        if self.orden.situacion not in ("parcial", "recibida"):
            return self.orden.situacion
        if self.orden.recibida or self.recibido >= self.cantidad:
            return "recibida"
        return "parcial" if self.recibido else "pedida"


class Recepcion(models.Model):
    """Una entrega del proveedor: qué día, con qué papel y quién la recibió."""

    orden = models.ForeignKey(
        Orden, on_delete=models.CASCADE, related_name="recepciones"
    )
    fecha = models.DateField()
    remision = models.CharField("remisión o factura", max_length=40, blank=True)
    notas = models.CharField(max_length=300, blank=True)
    recibio = models.ForeignKey(**USUARIO)
    creada = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]
        verbose_name_plural = "recepciones"

    def __str__(self):
        return f"{self.orden.folio}, {self.fecha}"


class Recibido(models.Model):
    """Cuánto llegó de un renglón en esa entrega."""

    recepcion = models.ForeignKey(
        Recepcion, on_delete=models.CASCADE, related_name="recibidos"
    )
    renglon = models.ForeignKey(
        Renglon, on_delete=models.CASCADE, related_name="recibidos"
    )
    cantidad = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.cantidad} × {self.renglon.nombre}"  # noqa: RUF001


class SinArchivo(models.Manager):
    """El archivo pesa: solo se trae cuando alguien lo abre."""

    def get_queryset(self):
        """Todo lo demás."""
        campos = self.model._meta.fields
        archivos = [c.name for c in campos if isinstance(c, models.BinaryField)]
        return super().get_queryset().defer(*archivos)


class Foto(models.Model):
    """De que un servicio se hizo, o de cómo llegó algo; se toma al confirmarlo."""

    MAXIMO = 5  # caben de sobra en los 8 MB que recibe el servidor web

    recepcion = models.ForeignKey(
        Recepcion, on_delete=models.CASCADE, related_name="fotos"
    )
    archivo = models.BinaryField(editable=False)

    objects = SinArchivo()

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Foto de {self.recepcion}"


class Evidencia(models.Model):
    """Un papel del pago. No se borra: se anula y se dice por qué."""

    archivo = models.BinaryField(editable=False)  # PDF, o la foto en JPEG
    motivo_anulacion = models.CharField(max_length=300, blank=True)
    anulado_por = models.ForeignKey(**USUARIO, null=True)
    anulado = models.DateTimeField(null=True)

    objects = SinArchivo()

    class Meta:
        abstract = True


class Factura(Evidencia):
    """La que manda el proveedor: su PDF y su XML, de donde salen sus datos."""

    orden = models.ForeignKey(Orden, on_delete=models.PROTECT, related_name="facturas")
    # Vacíos solo en las que se guardaron antes de pedir el XML.
    xml = models.BinaryField(null=True, editable=False)
    folio_fiscal = models.CharField(max_length=36, blank=True)
    metodo = models.CharField(max_length=3, blank=True)  # PUE o PPD
    folio = models.CharField(max_length=40)
    fecha = models.DateField()
    total = models.DecimalField("total con IVA", max_digits=10, decimal_places=2)
    guardada_por = models.ForeignKey(**USUARIO)
    guardada = models.DateTimeField(default=timezone.now)
    # Lo que contestó el SAT al preguntarle si la factura sigue vigente.
    enlace_sat = models.CharField(max_length=300, blank=True)
    vigencia = models.BinaryField(null=True, editable=False)  # PDF, o foto en JPEG
    verificada_por = models.ForeignKey(**USUARIO, null=True)
    verificada = models.DateTimeField(null=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["folio_fiscal"],
                condition=Q(anulado=None) & ~Q(folio_fiscal=""),
                name="factura_una_sola_vez",
            ),
        ]

    def __str__(self):
        return f"{self.folio} de {self.orden}"

    @property
    def pagado(self) -> Decimal:
        """Lo que suman sus pagos, sin los anulados."""
        vigentes = (p.monto for p in self.pagos.all() if not p.anulado)
        return sum(vigentes, Decimal("0.00"))

    @property
    def saldo(self) -> Decimal:
        """Lo que falta por pagar."""
        return self.total - self.pagado


class Salida(MovimientoDelBanco):
    """Lo que salió de la cuenta: siempre es un pago, y todo pago lleva su factura.

    Con una sola transferencia se pueden pagar varias facturas del mismo proveedor. Lo
    único sin factura es regresar un depósito que no era de la Facultad.
    """

    devuelve = models.OneToOneField(
        Deposito, on_delete=models.PROTECT, null=True, related_name="devolucion"
    )


class Complemento(models.Model):
    """Con lo que el proveedor comprueba que recibió el pago de una factura PPD.

    Uno puede ser de varios pagos.
    """

    folio_fiscal = models.CharField(max_length=36, unique=True)
    xml = models.BinaryField(editable=False)
    archivo = models.BinaryField(editable=False)
    guardado_por = models.ForeignKey(**USUARIO)
    guardado = models.DateTimeField(default=timezone.now)

    objects = SinArchivo()

    def __str__(self):
        return self.folio_fiscal


class Egreso(Evidencia):
    """Lo que se le pagó a un proveedor, con su comprobante."""

    class Medio(models.TextChoices):
        """Cómo se pagó; en efectivo nunca: de la cuenta solo salen pagos."""

        TRANSFERENCIA = "transferencia", "Transferencia"
        CHEQUE = "cheque", "Cheque"
        TARJETA = "tarjeta", "Tarjeta"

    orden = models.ForeignKey(Orden, on_delete=models.PROTECT, related_name="pagos")
    # Vacía mientras no llega: hay veces que se paga antes.
    factura = models.ForeignKey(
        Factura, on_delete=models.PROTECT, null=True, related_name="pagos"
    )
    fecha = models.DateField()
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    medio = models.CharField(max_length=13, choices=Medio.choices)
    clave = models.CharField("rastreo o número de cheque", max_length=40)
    motivo = models.CharField("por qué se pagó antes", max_length=300, blank=True)
    pagado_por = models.ForeignKey(**USUARIO)
    registrado = models.DateTimeField(default=timezone.now)
    # Con ella está conciliado: el pago ya se vio en la cuenta.
    salida = models.ForeignKey(
        Salida, on_delete=models.SET_NULL, null=True, related_name="pagos"
    )
    complemento = models.ForeignKey(
        Complemento, on_delete=models.PROTECT, null=True, related_name="pagos"
    )

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"${self.monto:,.2f} de {self.factura or self.orden}"

    @property
    def espera_complemento(self) -> bool:
        """En una factura de contado, nunca."""
        if self.anulado or self.complemento_id or not self.factura:
            return False
        return self.factura.metodo == "PPD"
