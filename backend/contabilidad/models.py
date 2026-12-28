"""Modelos de rubros, centros de costo, clasificaciones, gastos y cierres."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Case, Q, Value, When
from django.db.models.functions import Upper


class Rubro(models.Model):
    """Categoría contable para agrupar ingresos o egresos."""

    class Tipo(models.TextChoices):
        """Naturaleza del rubro."""

        INGRESO = "ingreso", "Ingreso"
        EGRESO = "egreso", "Egreso"

    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=140)
    tipo = models.CharField(max_length=10, choices=Tipo.choices, db_index=True)
    descripcion = models.CharField(max_length=300, blank=True)
    orden = models.PositiveSmallIntegerField(default=1)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["tipo", "orden", "codigo"]
        verbose_name = "rubro contable"
        verbose_name_plural = "rubros contables"

    def __str__(self):
        return f"{self.codigo} - {self.nombre}"


class CentroCosto(models.Model):
    """Área o dependencia interna a la que se asigna el gasto."""

    clave = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=120)
    orden = models.PositiveSmallIntegerField(default=1)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["orden", "clave"]
        verbose_name = "centro de costo"
        verbose_name_plural = "centros de costo"

    def __str__(self):
        return f"{self.clave} - {self.nombre}"


class ClasificacionConcepto(models.Model):
    """Liga un concepto de cobro (Pagos) con su rubro contable de ingreso."""

    concepto = models.OneToOneField(
        "pagos.Concepto",
        on_delete=models.CASCADE,
        related_name="clasificacion_contable",
    )
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, related_name="conceptos")
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "clasificación de concepto"
        verbose_name_plural = "clasificaciones de conceptos"

    def __str__(self):
        return f"{self.concepto} -> {self.rubro.codigo}"


class ClasificacionOrden(models.Model):
    """Asigna rubro de egreso y centro de costo a una orden de compra."""

    orden = models.OneToOneField(
        "compras.Orden",
        on_delete=models.CASCADE,
        related_name="clasificacion_contable",
    )
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, related_name="ordenes")
    centro = models.ForeignKey(
        CentroCosto,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ordenes",
    )
    notas = models.CharField(max_length=200, blank=True)
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "clasificación de orden"
        verbose_name_plural = "clasificaciones de órdenes"

    def __str__(self):
        return f"{self.orden.folio} -> {self.rubro.codigo}"


class GastoDirectoQuerySet(models.QuerySet):
    """Evita cargar los bytes del PDF del comprobante en listados."""

    def sin_comprobante(self):
        """Agrega ``con_comprobante`` y pospone ``comprobante_pdf``."""
        return self.defer("comprobante_pdf").annotate(
            con_comprobante=Case(
                When(comprobante_pdf__isnull=True, then=Value(False)),
                default=Value(True),
                output_field=models.BooleanField(),
            )
        )


class GastoDirecto(models.Model):
    """Gasto fuera de compras (comisiones, servicios, viáticos). Nunca en efectivo."""

    class Tipo(models.TextChoices):
        """Categoría operativa del gasto directo."""

        COMISION = "comision", "Comisión bancaria"
        SERVICIO = "servicio", "Servicio / suscripción"
        VIATICOS = "viaticos", "Viáticos / evento"
        OTRO = "otro", "Otro gasto con factura"

    class Medio(models.TextChoices):
        """De la cuenta no sale efectivo."""

        TRANSFERENCIA = "transferencia", "Transferencia"
        CARGO_BANCO = "cargo_banco", "Cargo automático del banco"
        CHEQUE = "cheque", "Cheque"
        TARJETA = "tarjeta", "Tarjeta"

    class Estado(models.TextChoices):
        """Estado de autorización del gasto."""

        PENDIENTE = "pendiente", "Por autorizar"
        AUTORIZADO = "autorizado", "Autorizado"
        ANULADO = "anulado", "Anulado"

    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.OTRO)
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, related_name="gastos")
    centro = models.ForeignKey(
        CentroCosto,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="gastos",
    )
    fecha = models.DateField(db_index=True)
    monto = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    medio = models.CharField(
        max_length=14, choices=Medio.choices, default=Medio.TRANSFERENCIA
    )
    descripcion = models.CharField(max_length=250)
    beneficiario = models.CharField(max_length=200)
    rfc = models.CharField(max_length=13, blank=True)
    folio_fiscal = models.CharField(max_length=36, blank=True)
    folio_factura = models.CharField(max_length=40, blank=True)
    clave = models.CharField(max_length=40, blank=True)
    notas = models.CharField(max_length=400, blank=True)
    estado = models.CharField(
        max_length=12,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        db_index=True,
    )
    comprobante_pdf = models.BinaryField(null=True, blank=True, editable=False)
    comprobante_nombre = models.CharField(max_length=160, blank=True)
    salida = models.OneToOneField(
        "compras.Salida",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="gasto_directo",
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    autorizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    autorizado_en = models.DateTimeField(null=True, blank=True)
    motivo_anulacion = models.CharField(max_length=300, blank=True)
    anulado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    anulado_en = models.DateTimeField(null=True, blank=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    objects = GastoDirectoQuerySet.as_manager()

    class Meta:
        ordering = ["-fecha", "-id"]
        constraints = [
            models.UniqueConstraint(
                Upper("folio_fiscal"),
                condition=Q(estado__in=("pendiente", "autorizado"))
                & ~Q(folio_fiscal=""),
                name="gasto_directo_uuid_unico",
            ),
        ]
        verbose_name = "gasto directo"
        verbose_name_plural = "gastos directos"

    def __str__(self):
        return f"GD-{self.pk or 0:04d} - {self.descripcion}"

    @property
    def folio(self) -> str:
        """Folio legible del gasto directo."""
        return f"GD-{self.pk:04d}"


class CierreMensual(models.Model):
    """Corte contable mensual con instantánea numérica que bloquea cambios."""

    class Estado(models.TextChoices):
        """Situación del cierre."""

        CERRADO = "cerrado", "Cerrado"
        REABIERTO = "reabierto", "Reabierto"

    anio = models.PositiveSmallIntegerField()
    mes = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    estado = models.CharField(
        max_length=10, choices=Estado.choices, default=Estado.CERRADO
    )
    ingresos_registrados = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    egresos_compras = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    egresos_directos = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    resultado_neto = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    ingresos_banco = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    egresos_banco = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    pendientes_conciliar = models.PositiveIntegerField(default=0)
    notas = models.CharField(max_length=400, blank=True)
    cerrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    cerrado_en = models.DateTimeField(auto_now_add=True)
    reabierto_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    reabierto_en = models.DateTimeField(null=True, blank=True)
    motivo_reapertura = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-anio", "-mes"]
        constraints = [
            models.UniqueConstraint(fields=("anio", "mes"), name="cierre_mensual_unico")
        ]
        verbose_name = "cierre mensual"
        verbose_name_plural = "cierres mensuales"

    def __str__(self):
        return f"{self.anio}-{self.mes:02d} ({self.get_estado_display()})"
