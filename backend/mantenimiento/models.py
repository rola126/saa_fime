"""El equipo de los talleres, las fallas, la limpieza, las rutinas y los insumos."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Exists, F, OuterRef, Q
from django.db.models.functions import Coalesce, Upper

from compras.models import Recibido, Renglon, Requerido
from pagos.models import Concepto


class EquipoQuerySet(models.QuerySet):
    """Cómo está cada uno, según sus fallas."""

    def con_fallas(self):
        """Está por reparar mientras tenga una falla abierta: no se anota aparte."""
        abiertas = Solicitud.objects.filter(
            equipo=models.OuterRef("pk"), estado__in=Solicitud.ABIERTAS
        )
        return self.annotate(
            por_reparar=models.Exists(abiertas),
            gastado=models.Sum("fallas__avances__costo"),
        ).order_by("lugar", "nombre", "id")  # al sumar, Django olvida el de siempre


class Equipo(models.Model):
    """Algo de un taller o laboratorio. No se borra: se da de baja y se dice por qué."""

    nombre = models.CharField("qué es", max_length=120)
    lugar = models.CharField("taller o laboratorio", max_length=120)
    numero = models.CharField("número de inventario", max_length=60, blank=True)
    marca = models.CharField("marca, modelo y serie", max_length=200, blank=True)
    materias = models.CharField("materias que lo usan", max_length=200, blank=True)
    registrado = models.DateTimeField(auto_now_add=True)
    baja = models.DateTimeField(null=True, editable=False)
    motivo_baja = models.CharField(max_length=300, blank=True)

    objects = EquipoQuerySet.as_manager()

    class Meta:
        ordering = ["lugar", "nombre", "id"]
        constraints = [
            models.UniqueConstraint(
                Upper("numero"),
                condition=~models.Q(numero=""),
                name="numero_de_inventario_unico",
            ),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.lugar})"


class RutinaQuerySet(models.QuerySet):
    """Las que se tienen que hacer."""

    def vigentes(self):
        """Ni pausadas ni de un equipo que ya no se usa."""
        return self.filter(
            models.Q(equipo=None) | models.Q(equipo__baja=None), activa=True
        )


class Rutina(models.Model):
    """Lo que se limpia y se revisa cada tanto, para que no falle (TPM)."""

    class Cada(models.IntegerChoices):
        """En días."""

        DIA = 1, "Cada día"
        SEMANA = 7, "Cada semana"
        QUINCENA = 14, "Cada dos semanas"
        MES = 30, "Cada mes"
        TRIMESTRE = 91, "Cada tres meses"
        SEMESTRE = 182, "Cada seis meses"
        ANIO = 365, "Cada año"

    titulo = models.CharField("qué se hace", max_length=120)
    lugar = models.CharField(max_length=120)
    equipo = models.ForeignKey(
        Equipo, on_delete=models.PROTECT, null=True, blank=True, related_name="rutinas"
    )
    categoria = models.CharField(max_length=12)  # las de Solicitud
    puntos = models.TextField("qué se revisa, uno por renglón", max_length=2000)
    cada = models.PositiveSmallIntegerField("cada cuánto", choices=Cada.choices)
    toca = models.DateField("cuándo toca")
    # Nulo: quien atiende mantenimiento. Con su nombre, él la ve y la hace.
    quien = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    activa = models.BooleanField(default=True)

    objects = RutinaQuerySet.as_manager()

    class Meta:
        ordering = ["toca", "lugar", "id"]

    def __str__(self):
        return f"{self.titulo} ({self.lugar})"


class Revision(models.Model):
    """Una vez que se hizo la rutina: quién, cuándo y qué salió mal."""

    rutina = models.ForeignKey(
        Rutina, on_delete=models.CASCADE, related_name="revisiones"
    )
    tocaba = models.DateField()
    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    mal = models.TextField("los puntos que salieron mal", blank=True)
    nota = models.TextField(max_length=2000, blank=True)

    class Meta:
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"{self.rutina_id}: {self.tocaba}"


class Solicitud(models.Model):
    """Una falla que alguien reportó, o la limpieza que pidió."""

    class Categoria(models.TextChoices):
        """Quién la suele resolver depende de esto."""

        ELECTRICO = "electrico", "Eléctrico e iluminación"
        CLIMA = "clima", "Clima"
        AGUA = "agua", "Agua y drenaje"
        COMPUTO = "computo", "Cómputo y red"
        LABORATORIO = "laboratorio", "Equipo de laboratorio"
        MOBILIARIO = "mobiliario", "Mobiliario y edificio"
        LIMPIEZA = "limpieza", "Limpieza"
        OTRO = "otro", "Otro"

    class Estado(models.TextChoices):
        """En qué va."""

        NUEVA = "nueva", "Nueva"
        EN_PROCESO = "en_proceso", "En proceso"
        TERMINADA = "terminada", "Terminada"
        DESCARTADA = "descartada", "Descartada"

    ABIERTAS = (Estado.NUEVA, Estado.EN_PROCESO)

    titulo = models.CharField("qué falla", max_length=120)
    lugar = models.CharField(max_length=120)
    equipo = models.ForeignKey(
        Equipo, on_delete=models.PROTECT, null=True, blank=True, related_name="fallas"
    )
    # Si salió al hacer una rutina, de cuál y en qué punto: así no se reporta dos veces.
    rutina = models.ForeignKey(
        Rutina,
        on_delete=models.PROTECT,
        null=True,
        editable=False,
        related_name="fallas",
    )
    punto = models.CharField(max_length=120, blank=True, editable=False)
    categoria = models.CharField(max_length=12, choices=Categoria.choices)
    urgente = models.BooleanField(default=False)
    detalle = models.TextField(max_length=2000, blank=True)
    # Texto libre: también la atienden proveedores, que no están en Empleados.
    responsable = models.CharField("quién la atiende", max_length=120, blank=True)
    estado = models.CharField(
        max_length=10, choices=Estado.choices, default=Estado.NUEVA
    )
    reportada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    reportada_por_alumno = models.ForeignKey(
        "constancias.Alumno",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fallas_reportadas",
    )
    alumno_nombre = models.CharField(max_length=200, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha", "-id"]
        verbose_name_plural = "solicitudes"

    def __str__(self):
        return f"{self.folio} {self.titulo}"

    @property
    def folio(self) -> str:
        """Número con el que se le nombra: ``M-0001``."""
        return f"M-{self.pk:04d}"


class SinFoto(models.Manager):
    """Pospone los bytes de la fotografía hasta que alguien la abra."""

    def get_queryset(self):
        """Lista sin cargar ``imagen``."""
        return super().get_queryset().defer("imagen")


class FotoFalla(models.Model):
    """Fotografía opcional que adjunta un alumno al reportar una falla."""

    MAXIMO = 3

    solicitud = models.ForeignKey(
        Solicitud, on_delete=models.CASCADE, related_name="fotos"
    )
    imagen = models.BinaryField(editable=False)
    fecha = models.DateTimeField(auto_now_add=True)

    objects = SinFoto()

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"Foto {self.pk} de {self.solicitud_id}"


class Avance(models.Model):
    """Un paso del seguimiento: quién la movió, a qué estado y qué anotó."""

    solicitud = models.ForeignKey(
        Solicitud, on_delete=models.CASCADE, related_name="avances"
    )
    estado = models.CharField(max_length=10, choices=Solicitud.Estado.choices)
    responsable = models.CharField(max_length=120, blank=True)
    nota = models.TextField(max_length=2000, blank=True)
    costo = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["fecha", "id"]

    def __str__(self):
        return f"{self.solicitud_id}: {self.estado}"


def _suma(qs) -> Coalesce:
    """La suma de sus cantidades, para una subconsulta."""
    suma = qs.order_by().annotate(n=models.Func("cantidad", function="SUM"))
    return Coalesce(
        models.Subquery(suma.values("n")),
        Decimal(0),
        output_field=models.DecimalField(max_digits=12, decimal_places=2),
    )


class InsumoQuerySet(models.QuerySet):
    """Cuánto hay, cuánto viene en camino y qué hay que pedir."""

    def con_existencias(self):
        """``por_llegar``: lo que ya se pidió, tenga o no su orden."""
        unidad = OuterRef("unidad")
        misma = Q(unidad__iexact=unidad) | Q(unidad="")
        producto = OuterRef("producto")
        vivos = Renglon.objects.filter(orden__cancelada=None)
        en_orden = vivos.filter(misma, producto=producto, orden__recibida=None)
        llego = Recibido.objects.filter(
            Q(renglon__unidad__iexact=unidad) | Q(renglon__unidad=""),
            renglon__producto=producto,
            renglon__orden__cancelada=None,
            renglon__orden__recibida=None,
        )
        sin_orden = Requerido.objects.filter(
            ~Exists(vivos.filter(requerido=OuterRef("pk"))),
            misma,
            nombre__iexact=OuterRef("producto__nombre"),
            motivo="",
        )
        return self.select_related("producto").annotate(
            hay=_suma(Movimiento.objects.filter(insumo=OuterRef("pk"))),
            por_llegar=_suma(en_orden) - _suma(llego) + _suma(sin_orden),
        )

    def por_pedir(self):
        """Ya se llegó al límite, contando lo que viene en camino."""
        return self.con_existencias().filter(
            activo=True, minimo__gte=F("hay") + F("por_llegar")
        )


class Insumo(models.Model):
    """Algo que se gasta. Su nombre es el del catálogo de Compras, que es uno solo."""

    class Tipo(models.TextChoices):
        """Para qué se usa."""

        LIMPIEZA = "limpieza", "Limpieza"
        MANTENIMIENTO = "mantenimiento", "Mantenimiento"

    producto = models.OneToOneField(
        Concepto, on_delete=models.PROTECT, related_name="insumo"
    )
    tipo = models.CharField(max_length=13, choices=Tipo.choices)
    # En la que se gasta: se puede comprar por caja.
    unidad = models.CharField(max_length=20)
    almacen = models.CharField("a dónde entra lo que se compra", max_length=120)
    minimo = models.DecimalField("avisar cuando queden", max_digits=8, decimal_places=2)
    deseado = models.DecimalField("cuánto debe haber", max_digits=8, decimal_places=2)
    activo = models.BooleanField(default=True)

    objects = InsumoQuerySet.as_manager()

    class Meta:
        ordering = ["producto__nombre"]

    def __str__(self):
        return self.producto.nombre


class Movimiento(models.Model):
    """Lo que entró o salió de un almacén. No se cambia: se corrige con otro."""

    class Tipo(models.TextChoices):
        """Por qué cambió."""

        ENTRADA = "entrada", "Entró"
        SALIDA = "salida", "Salió"
        TRASLADO = "traslado", "Se cambió de almacén"
        CONTEO = "conteo", "Se contó"

    insumo = models.ForeignKey(
        Insumo, on_delete=models.PROTECT, related_name="movimientos"
    )
    tipo = models.CharField(max_length=8, choices=Tipo.choices)
    # Con signo: lo que hay es su suma.
    cantidad = models.DecimalField(max_digits=10, decimal_places=2)
    almacen = models.CharField(max_length=120)
    nota = models.CharField(max_length=300, blank=True)
    # Si entró solo, al confirmar una compra.
    recibido = models.ForeignKey(
        Recibido, on_delete=models.CASCADE, null=True, related_name="+"
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.cantidad} {self.insumo}"
