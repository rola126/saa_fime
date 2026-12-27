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
