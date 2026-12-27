"""El equipo de los talleres, las fallas, lo que se pide de limpieza y su avance."""

from django.conf import settings
from django.db import models
from django.db.models.functions import Upper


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
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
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
