"""Lo que se cobra, las fichas que se entregan y los pagos que se confirman."""

from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.validators import (
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models
from django.db.models.functions import Coalesce, Upper
from django.utils import timezone

from constancias.models import LARGO_CODIGO, Alumno, Documento, nuevo_codigo
from constancias.pdf import texto_de
from constancias.periodos import SEMESTRE, semestre_de


class TipoPersona(models.TextChoices):
    """Quién paga: hay cosas que solo se le cobran a unos."""

    ALUMNO = "alumno", "Alumno"
    EXALUMNO = "exalumno", "Exalumno"
    EXTERNO = "externo", "Externo"


def perfil_de(alumno: Alumno) -> str:
    """Egresado o de baja, ya no se le cobra como alumno; sin clasificar, todavía sí."""
    ya_no = (Alumno.Estado.EGRESADO, Alumno.Estado.BAJA)
    return TipoPersona.EXALUMNO if alumno.estado in ya_no else TipoPersona.ALUMNO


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
    # Cuota, examen, reingreso, baja: se carga en la cuenta del alumno, por semestre, y
    # solo se paga desde ahí; así no se le cobra dos veces.
    en_cuenta = models.BooleanField(default=False)
    # La cuota interna: se carga sola a los activos al empezar cada ciclo y, si no la
    # pagan en su plazo, no se les da otro servicio.
    cada_ciclo = models.BooleanField(default=False)
    # Desde que se le carga a cada quien; vacío, nadie ha dicho cuántos.
    dias_para_pagar = models.PositiveSmallIntegerField(null=True, blank=True)
    # Lo que se debe se puede ir pagando en partes; la cuota interna, nunca.
    en_parcialidades = models.BooleanField(default=False)
    # Una constancia, una credencial: ya pagada, alguien tiene que hacerla y darla.
    se_entrega = models.BooleanField(default=False)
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
            models.CheckConstraint(
                condition=~models.Q(cada_ciclo=True, en_parcialidades=True),
                name="la_cuota_se_paga_completa",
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


class FichaQuerySet(models.QuerySet):
    """Las fichas que se han hecho."""

    def por_entregar(self):
        """Las pagadas a las que les falta algo; primero la que se validó antes.

        La misma cuenta que ``Ficha.por_entregar``, hecha en la base.
        """
        # shortcut: cuenta en todas las pagadas (0.3 s con 6,000); guardar en la ficha
        # que ya se entregó si un día tarda.
        piezas = (
            Renglon.objects.filter(
                ficha=models.OuterRef("pk"), concepto__se_entrega=True
            )
            .order_by()
            .values("ficha")
            .annotate(n=models.Sum("cantidad"))
            .values("n")
        )
        suyos = models.Q(pk=models.OuterRef("documento")) | models.Q(
            ficha=None,
            alumno=models.OuterRef("alumno"),
            recibo=models.OuterRef("referencia"),
        )
        hechos = (
            Documento.objects.filter(suyos, cancelado=False)
            .exclude(estado_pago=Documento.Pago.PENDIENTE)
            .order_by()
            .annotate(uno=models.Value(1))
            .values("uno")
            .annotate(n=models.Count("pk"))
            .values("n")
        )
        pago = Pago.objects.filter(ficha=models.OuterRef("pk"), anulado=None)
        return (
            self.filter(entregada=None)
            .annotate(
                validada=models.Subquery(pago.values("confirmado")[:1]),
                piezas=models.Subquery(piezas),
                hechos=Coalesce(models.Subquery(hechos), 0),
            )
            .filter(validada__isnull=False, piezas__gt=models.F("hechos"))
            .order_by("validada")
        )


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
    fecha_ticket = models.DateField(null=True)  # el día que pagó, también según él
    # Por qué no se aceptó su último aviso; lo lee el alumno y puede avisar otra vez.
    rechazo = models.CharField(max_length=300, blank=True)
    # Quien paga la revisó desde su enlace: vacía si está bien; si no, qué está mal.
    revisada = models.DateTimeField(null=True)
    objecion = models.CharField(max_length=300, blank=True)
    # El que hizo la secretaria: se libera con el pago y el alumno lo descarga.
    documento = models.OneToOneField(
        Documento, null=True, on_delete=models.PROTECT, related_name="ficha"
    )
    # Lo que no se hace en Trámites: una persona dice que ya se lo dio.
    entregada = models.DateTimeField(null=True)
    entregada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    nota_de_entrega = models.CharField(max_length=300, blank=True)
    # Vacío: se la hizo el alumno, de lo que debe, en su página.
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )

    objects = FichaQuerySet.as_manager()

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
            f"{r.nombre} ({r.cantidad})" if r.cantidad > 1 else r.nombre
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
    def por_entregar(self) -> list[str]:
        """Lo que ya pagó y falta darle; una vez por cada uno que pidió.

        Cuenta como hecho su documento y los que lleven el número de ficha como recibo,
        si no se entregan con otra.
        """
        if self.pago is None or self.entregada:
            return []
        renglones = [r for r in self.renglones.all() if r.concepto.se_entrega]
        faltan = [r.concepto.nombre for r in renglones for _ in range(r.cantidad)]
        if not faltan:
            return []
        suyos = models.Q(pk=self.documento_id)
        if self.alumno_id:
            suyos |= models.Q(ficha=None, alumno=self.alumno_id, recibo=self.referencia)
        hechos = Documento.objects.filter(suyos, cancelado=False).exclude(
            estado_pago=Documento.Pago.PENDIENTE
        )
        for nombre in hechos.values_list("tipo__nombre", flat=True):
            # El que se llama igual o, si se cobra con otro nombre, el primero.
            iguales = (f for f in faltan if f.casefold() == nombre.casefold())
            if faltan:
                faltan.remove(next(iguales, faltan[0]))
        return faltan

    @property
    def situacion(self) -> str:
        """No se guarda: sale del pago, del aviso y del plazo."""
        if self.pago:
            return "pagada"
        if self.avisada:  # aunque venza mientras se rastrea
            return "por_rastrear"
        return "por_pagar" if self.vence > timezone.now() else "vencida"


# Con este motivo es como si no se hubiera cargado: se puede volver a cargar.
DESHECHO = "Se deshizo la carga"


class AdeudoQuerySet(models.QuerySet):
    """Lo que se les ha cargado a los alumnos."""

    def sin_deshechos(self):
        """Lo que se cargó de verdad, aunque después se quitara o condonara."""
        return self.exclude(motivo=DESHECHO)

    def con_cubierto(self):
        """Cuánto se validó ya de cada uno, sumadas sus parcialidades."""
        # Una ficha tiene a lo más un pago sin anular: ningún renglón se suma dos veces.
        suyo = (
            Renglon.objects.filter(
                adeudo=models.OuterRef("pk"),
                ficha__pagos__isnull=False,
                ficha__pagos__anulado=None,
            )
            .order_by()
            .values("adeudo")
            .annotate(total=models.Sum(Coalesce("cubre", "precio")))
            .values("total")
        )
        return self.annotate(cubierto=Coalesce(models.Subquery(suyo), Decimal(0)))

    def por_cobrar(self):
        """Ni cancelados ni pagados por completo."""
        return self.con_cubierto().filter(
            cubierto__lt=models.F("monto"), cancelado=None
        )


class Adeudo(models.Model):
    """Algo que un alumno debe de un ciclo escolar, aunque todavía no tenga ficha.

    Una ficha vence; lo que se debe, no. Cuándo se pagó sale de su ficha.
    """

    alumno = models.ForeignKey(Alumno, on_delete=models.PROTECT, related_name="adeudos")
    concepto = models.ForeignKey(Concepto, on_delete=models.PROTECT, related_name="+")
    # El ciclo («2027-1»), no el semestre en que va: quien repite también lo debe.
    semestre = models.CharField(max_length=6, validators=[RegexValidator(SEMESTRE)])
    # Para distinguir dos iguales del mismo ciclo: la materia del examen.
    detalle = models.CharField(max_length=100, blank=True)
    # Copia del precio: si la cuota sube, lo que ya se debía vale igual.
    monto = models.DecimalField(
        max_digits=8, decimal_places=2, validators=[MinValueValidator(1)]
    )
    cargado = models.DateTimeField(default=timezone.now)
    # Vacío: lo cargó el sistema, al empezar el ciclo.
    cargado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    # No se borra: se quita, o la dirección lo condona, y se dice por qué.
    cancelado = models.DateTimeField(null=True)
    condonado = models.BooleanField(default=False)
    cancelado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )
    motivo = models.CharField(max_length=300, blank=True)

    objects = AdeudoQuerySet.as_manager()

    class Meta:
        ordering = ["semestre", "id"]
        constraints = [
            models.UniqueConstraint(
                "alumno",
                "concepto",
                "semestre",
                Upper("detalle"),
                condition=models.Q(cancelado=None),
                name="adeudo_una_sola_vez",
            ),
        ]

    def __str__(self):
        return f"{self.concepto}, {self.de}"

    @property
    def de(self) -> str:
        """De cuándo y de qué: «enero – junio 2027, Cálculo II»."""
        return ", ".join(filter(None, [texto_de(self.semestre).lower(), self.detalle]))

    @property
    def limite(self) -> date | None:
        """El último día para pagar la cuota de este ciclo; la de otro ya no tiene."""
        dias = self.concepto.dias_para_pagar
        pasada = self.semestre < semestre_de(timezone.localdate())
        if dias is None or pasada or not self.concepto.cada_ciclo:
            return None
        return timezone.localtime(self.cargado).date() + timedelta(days=dias)

    @property
    def abonos(self) -> list:
        """Los renglones ya validados, del más viejo al más nuevo."""
        suyos = [r for r in self.renglones.all() if r.ficha.pago and r.cubierto]
        return sorted(suyos, key=lambda r: r.ficha.pago.pk)

    @property
    def saldo(self) -> Decimal:
        """Lo que falta para cubrirlo."""
        return self.monto - sum(r.cubierto for r in self.abonos)

    @property
    def ficha(self) -> Ficha | None:
        """Con la que se acabó de pagar o, si no, con la que se puede pagar hoy."""
        if self.saldo <= 0:
            return self.abonos[-1].ficha
        fichas = (r.ficha for r in self.renglones.all())
        abiertas = ("por_pagar", "por_rastrear")
        return next((f for f in fichas if f.situacion in abiertas), None)

    @property
    def situacion(self) -> str:
        """No se guarda: sale de su ficha."""
        if self.cancelado:
            return "condonado" if self.condonado else "cancelado"
        if self.saldo <= 0:
            return "pagado"
        return "en_ficha" if self.ficha else "por_cobrar"


class CuentaDeBanco(models.Model):
    """A dónde pagan los alumnos. Cada cambio es un renglón nuevo: vale el último."""

    beneficiario = models.CharField(max_length=120)
    numero = models.CharField("número de cuenta", max_length=20)
    clabe = models.CharField("CLABE", max_length=18)
    puesta = models.DateTimeField(default=timezone.now)
    puesta_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.beneficiario}, cuenta {self.numero}, CLABE {self.clabe}"


class CuentaRevisada(models.Model):
    """De este alumno ya se cargó lo que debía de antes; si no hay nada, no debía."""

    alumno = models.OneToOneField(
        Alumno, on_delete=models.PROTECT, related_name="cuenta_revisada"
    )
    revisada = models.DateTimeField(default=timezone.now)
    revisada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    def __str__(self):
        return str(self.alumno)


class Renglon(models.Model):
    """Una cosa de las que cobra la ficha, como en un pedido."""

    ficha = models.ForeignKey(Ficha, on_delete=models.CASCADE, related_name="renglones")
    concepto = models.ForeignKey(Concepto, on_delete=models.PROTECT)
    adeudo = models.ForeignKey(
        Adeudo, on_delete=models.PROTECT, null=True, related_name="renglones"
    )
    detalle = models.CharField(max_length=150, blank=True)  # de cuándo es lo que debía
    cantidad = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    # Copia del precio: si el catálogo cambia, lo ya entregado vale igual.
    precio = models.DecimalField(max_digits=8, decimal_places=2)
    # Lo que se le abona a su adeudo si no depositó justo lo de la ficha.
    cubre = models.DecimalField(max_digits=8, decimal_places=2, null=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.cantidad} × {self.nombre}"  # noqa: RUF001

    @property
    def nombre(self) -> str:
        """Como sale en la ficha: «Cuota interna, enero – junio 2027»."""
        return ", ".join(filter(None, [str(self.concepto), self.detalle]))

    @property
    def importe(self):
        """Lo que suma a la ficha."""
        return self.cantidad * self.precio

    @property
    def cubierto(self) -> Decimal:
        """Lo que se le descuenta a su adeudo cuando la ficha está pagada."""
        return self.precio if self.cubre is None else self.cubre

    @property
    def en_parcialidades(self) -> bool:
        """Si a su adeudo se le puede abonar cualquier cantidad."""
        return self.adeudo_id is not None and self.concepto.en_parcialidades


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

    Se concilia con el pago que comprueba o, si no tiene ficha, diciendo qué fue. Si ya
    se buscó y no se puede, se aparta; el que se devuelve se cierra con su salida.
    """

    class Apartado(models.TextChoices):
        """Por qué no se concilia todavía."""

        SIN_IDENTIFICAR = "sin_identificar", "Sin identificar"
        POR_DEVOLVER = "por_devolver", "Por devolver"

    pago = models.OneToOneField(
        Pago, on_delete=models.PROTECT, null=True, related_name="deposito"
    )
    concepto = models.CharField(max_length=200, blank=True)  # qué fue, si no hay pago
    # Al conciliarlo se vacía; el devuelto lo conserva, con a quién y por qué.
    apartado = models.CharField(max_length=15, choices=Apartado, blank=True)
    nota = models.CharField(max_length=300, blank=True)
