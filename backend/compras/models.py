"""Las órdenes de compra y lo que lleva cada una.

Los productos y servicios están en ``pagos.Concepto`` y los proveedores en
``pagos.Tercero``: son los mismos que se venden y los mismos clientes, como en Dolibarr.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q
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

    # Situación → cómo se buscan. Lo último que le pasó es lo que cuenta.
    SITUACIONES = {
        "por_autorizar": Q(autorizada=None, cancelada=None),
        "autorizada": Q(autorizada__isnull=False, recibida=None, cancelada=None),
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
    autorizada = models.DateTimeField(null=True)
    autorizada_por = models.ForeignKey(**USUARIO, null=True)
    recibida = models.DateField(null=True)
    recibida_por = models.ForeignKey(**USUARIO, null=True)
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
        """En qué va: una de ``SITUACIONES``."""
        if self.cancelada:
            return "cancelada"
        if self.recibida:
            return "recibida"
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


class Renglon(models.Model):
    """Una cosa de las que se piden, con su costo sin IVA."""

    orden = models.ForeignKey(Orden, on_delete=models.CASCADE, related_name="renglones")
    producto = models.ForeignKey(Concepto, on_delete=models.PROTECT, related_name="+")
    # Copias: si el catálogo cambia, lo ya autorizado dice lo mismo.
    nombre = models.CharField(max_length=120)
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
