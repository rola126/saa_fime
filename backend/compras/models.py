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

from pagos.models import Concepto, Tercero

CENTAVO = Decimal("0.01")
USUARIO = {
    "to": settings.AUTH_USER_MODEL,
    "on_delete": models.PROTECT,
    "related_name": "+",
}


def al_centavo(monto: Decimal) -> Decimal:
    """Como se redondea en una factura."""
    return monto.quantize(CENTAVO, ROUND_HALF_UP)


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

    # Situación → cómo se buscan. Lo último que le pasó es lo que cuenta.
    SITUACIONES = {
        "por_autorizar": Q(autorizada=None, cancelada=None),
        "por_pedir": Q(
            autorizada__isnull=False, pedida=None, recibida=None, cancelada=None
        ),
        "por_recibir": Q(pedida__isnull=False, recibida=None, cancelada=None),
        "recibida": Q(recibida__isnull=False),
        "cancelada": Q(cancelada__isnull=False),
    }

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

    @property
    def monto_iva(self) -> Decimal:
        """El IVA de toda la orden."""
        return al_centavo(self.subtotal * self.iva / 100)

    @property
    def total(self) -> Decimal:
        """Lo que se le va a pagar al proveedor."""
        return self.subtotal + self.monto_iva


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
