"""Lo que se cobra, las fichas que se entregan y los pagos que se confirman."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Upper
from django.utils import timezone

from constancias.models import LARGO_CODIGO, Alumno, Documento, nuevo_codigo


class TipoPersona(models.TextChoices):
    """Quién paga: hay cosas que solo se le cobran a unos."""

    ALUMNO = "alumno", "Alumno"
    EXALUMNO = "exalumno", "Exalumno"
    EXTERNO = "externo", "Externo"


def solo_alumnos() -> list[str]:
    """Una constancia nunca se le cobra a alguien de fuera: lo demás se marca."""
    return [TipoPersona.ALUMNO]


class Concepto(models.Model):
    """Un producto o servicio: lo que se cobra, lo que se compra, o las dos cosas."""

    # La clave y el precio son de lo que se cobra; lo que solo se compra no los lleva.
    clave = models.PositiveSmallIntegerField(
        unique=True,
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(99)],
    )
    nombre = models.CharField(max_length=120)
    numero = models.CharField("número de parte", max_length=40, blank=True)  # nuestro
    unidad = models.CharField(max_length=20, blank=True)  # pieza, caja, hora…
    precio = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )
    # Vence a los 5 días hábiles, no a las 72 horas.
    es_inscripcion = models.BooleanField("es inscripción", default=False)
    # A quién se le cobra: lista de ``TipoPersona``.
    para = models.JSONField(default=solo_alumnos)
    # Se anuncia en la página de alumnos y externos, solo a quien se le cobra.
    en_linea = models.BooleanField(default=False)
    activo = models.BooleanField("se cobra", default=True)
    se_compra = models.BooleanField(default=False)

    class Meta:
        ordering = ["nombre"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(activo=False)
                | models.Q(clave__isnull=False, precio__isnull=False),
                name="lo_que_se_cobra_lleva_precio",
            ),
            models.UniqueConstraint(
                Upper("numero"),
                condition=~models.Q(numero=""),
                name="numero_de_parte_unico",
            ),
        ]

    def __str__(self):
        return self.nombre


class Tercero(models.Model):
    """Un cliente sin matrícula o un proveedor: una persona o una empresa.

    Como en Dolibarr, se registra una vez y se reutiliza; puede ser las dos cosas. Su
    número hace las veces de matrícula en el número de ficha.
    """

    nombre = models.CharField(max_length=200)
    es_proveedor = models.BooleanField(default=False)
    rfc = models.CharField("RFC", max_length=13, blank=True)
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    correo = models.EmailField(blank=True)

    class Meta:
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(Upper("nombre"), name="tercero_una_sola_vez"),
        ]

    def __str__(self):
        return self.nombre


class Ficha(models.Model):
    """La hoja con la que se paga en el banco: de un alumno o de otro cliente."""

    # Uno de los dos: con matrícula, el alumno; si no, el tercero.
    alumno = models.ForeignKey(Alumno, on_delete=models.PROTECT, null=True)
    tercero = models.ForeignKey(Tercero, on_delete=models.PROTECT, null=True)
    # Se guarda: quien hoy es alumno, después será exalumno.
    tipo = models.CharField(max_length=8, choices=TipoPersona)
    # El número de ficha. Banorte no lo captura: el estado de cuenta no lo trae.
    referencia = models.CharField(max_length=15, unique=True)
    # Va en el QR: con él, el alumno avisa que pagó. La referencia se puede adivinar.
    codigo = models.CharField(
        max_length=LARGO_CODIGO, unique=True, editable=False, default=nuevo_codigo
    )
    monto = models.DecimalField(max_digits=8, decimal_places=2)  # de sus renglones
    creada = models.DateTimeField(default=timezone.now)
    vence = models.DateTimeField()
    # El alumno dijo que ya transfirió o trajo su ticket: falta encontrar el depósito.
    avisada = models.DateTimeField(null=True)
    # El del ticket o, por SPEI, la clave de rastreo: como lo escribió él.
    folio_ticket = models.CharField(max_length=40, blank=True)
    # Por qué no se aceptó su último aviso; lo lee el alumno y puede avisar otra vez.
    rechazo = models.CharField(max_length=300, blank=True)
    # Quien paga la revisó desde su enlace: vacía si está bien; si no, qué está mal.
    revisada = models.DateTimeField(null=True)
    objecion = models.CharField(max_length=300, blank=True)
    # El que hizo la secretaria: se libera con el pago y el alumno lo descarga.
    documento = models.OneToOneField(
        Documento, null=True, on_delete=models.PROTECT, related_name="ficha"
    )
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-creada", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(alumno__isnull=False, tercero=None)
                | models.Q(alumno=None, tercero__isnull=False),
                name="ficha_de_alguien",
            )
        ]

    def __str__(self):
        return self.referencia

    @property
    def pagador(self) -> Alumno:
        """El alumno o, sin matrícula, el tercero."""
        return self.alumno or Alumno(nombre=self.tercero.nombre)

    @property
    def concepto(self) -> str:
        """Todo lo que cobra, en una línea: «Curso de soldadura (3), Credencial»."""
        return ", ".join(
            f"{r.concepto} ({r.cantidad})" if r.cantidad > 1 else str(r.concepto)
            for r in self.renglones.all()
        )

    @property
    def pago(self):
        """Lo que se validó, o ``None``; si está en el banco, tiene su depósito."""
        return next((p for p in self.pagos.all() if p.anulado is None), None)

    @property
    def descargable(self) -> Documento | None:
        """Su documento, solo si esta ficha está pagada y Trámites deja entregarlo."""
        listo = self.pago and self.documento and self.documento.pdf_disponible
        return self.documento if listo else None

    @property
    def situacion(self) -> str:
        """No se guarda: sale del pago, del aviso y del plazo."""
        if self.pago:
            return "pagada"
        if self.avisada:  # aunque venza mientras se rastrea
            return "por_rastrear"
        return "por_pagar" if self.vence > timezone.now() else "vencida"


class Renglon(models.Model):
    """Una cosa de las que cobra la ficha, como en un pedido."""

    ficha = models.ForeignKey(Ficha, on_delete=models.CASCADE, related_name="renglones")
    concepto = models.ForeignKey(Concepto, on_delete=models.PROTECT)
    cantidad = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    # Copia del precio: si el catálogo cambia, lo ya entregado vale igual.
    precio = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.cantidad} × {self.concepto}"  # noqa: RUF001

    @property
    def importe(self):
        """Lo que suma a la ficha."""
        return self.cantidad * self.precio


class FotoTicket(models.Model):
    """Una cara del ticket del banco. Quién la subió queda en la bitácora."""

    ficha = models.ForeignKey(Ficha, on_delete=models.PROTECT, related_name="fotos")
    imagen = models.BinaryField(editable=False)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Foto del ticket de {self.ficha}"


class Pago(models.Model):
    """Lo que una persona validó que se pagó de una ficha."""

    ficha = models.ForeignKey(Ficha, on_delete=models.PROTECT, related_name="pagos")
    fecha = models.DateField()
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    clave = models.CharField(max_length=40)  # folio del ticket o clave de rastreo
    motivo = models.CharField(max_length=300, blank=True)  # si algo no cuadraba
    confirmado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    confirmado = models.DateTimeField(default=timezone.now)
    # Una validación equivocada no se borra: se anula.
    motivo_anulacion = models.CharField(max_length=300, blank=True)
    anulado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    anulado = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-confirmado", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["ficha"],
                condition=models.Q(anulado__isnull=True),
                name="ficha_pagada_una_vez",
            ),
            # Al anular, el depósito queda libre para la ficha correcta.
            models.UniqueConstraint(
                fields=["fecha", "clave"],
                condition=models.Q(anulado__isnull=True),
                name="deposito_usado_una_vez",
            ),
        ]

    def __str__(self):
        return f"{self.ficha}: {self.clave}"


class ReciboOficial(models.Model):
    """El que se hace en el sistema de la Universidad: aquí queda como evidencia."""

    pago = models.OneToOneField(Pago, on_delete=models.PROTECT, related_name="recibo")
    folio = models.CharField(max_length=40)
    pdf = models.BinaryField(null=True, editable=False)
    guardado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    guardado = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return self.folio


class MovimientoDelBanco(models.Model):
    """Un renglón de la cuenta, tal como lo dio el banco."""

    fecha = models.DateField()
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    descripcion = models.CharField(max_length=500, blank=True)
    # Entre los del mismo día y monto: puede haber varios idénticos.
    orden = models.PositiveSmallIntegerField()
    archivo = models.CharField(max_length=120)
    subido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    subido = models.DateTimeField(default=timezone.now)
    conciliado = models.DateTimeField(null=True)
    # Vacío si se ligó solo, por su folio.
    conciliado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )

    class Meta:
        abstract = True
        ordering = ["-fecha", "-monto", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["fecha", "monto", "orden"], name="%(class)s_una_sola_vez"
            ),
        ]

    def __str__(self):
        return f"{self.fecha} ${self.monto} {self.descripcion}"


class Deposito(MovimientoDelBanco):
    """Lo que entró a la cuenta.

    Se concilia con el pago que comprueba o, si no tiene ficha, diciendo qué fue.
    """

    pago = models.OneToOneField(
        Pago, on_delete=models.PROTECT, null=True, related_name="deposito"
    )
    concepto = models.CharField(max_length=200, blank=True)  # qué fue, si no hay pago
