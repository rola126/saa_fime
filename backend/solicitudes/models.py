"""La cuenta de cada alumno, su código para entrar y lo que pide en línea."""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.crypto import salted_hmac

from constancias.models import Alumno, Documento, TipoDocumento


class Cuenta(models.Model):
    """La entrada de un alumno a su página. No es un usuario del sistema."""

    alumno = models.OneToOneField(
        Alumno, on_delete=models.CASCADE, related_name="cuenta"
    )
    contrasena = models.CharField(max_length=128, editable=False)  # solo su hash

    # Lo que la API y la bitácora le preguntan a quien entró.
    is_authenticated = True

    def __str__(self):
        return self.get_username()

    def get_username(self) -> str:
        """Como sale en la bitácora."""
        return f"alumno {self.alumno.matricula}"

    @property
    def sello(self) -> str:
        """Cambia con la contraseña: una nueva cierra las sesiones de la anterior."""
        return salted_hmac(
            "solicitudes.sesion", self.contrasena, algorithm="sha256"
        ).hexdigest()


class CodigoDeEntrada(models.Model):
    """El último que se le dio, para crear su contraseña; uno nuevo lo reemplaza."""

    alumno = models.OneToOneField(Alumno, on_delete=models.CASCADE, related_name="+")
    huella = models.CharField(max_length=128, editable=False)
    vence = models.DateTimeField()
    intentos = models.PositiveSmallIntegerField(default=0)

    def __str__(self):
        return f"Código de {self.alumno}"


class Solicitud(models.Model):
    """Un documento que pide el alumno; lo hace una persona, como siempre."""

    alumno = models.ForeignKey(
        Alumno, on_delete=models.PROTECT, related_name="solicitudes"
    )
    tipo = models.ForeignKey(TipoDocumento, on_delete=models.PROTECT, related_name="+")
    campos = models.JSONField(default=dict)  # lo que llenó, por clave
    creada = models.DateTimeField(default=timezone.now)
    documento = models.OneToOneField(
        Documento, null=True, on_delete=models.PROTECT, related_name="solicitud"
    )
    rechazo = models.CharField(max_length=300, blank=True)  # por qué no; lo lee él
    atendida = models.DateTimeField(null=True)
    atendida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="+"
    )

    class Meta:
        ordering = ["-creada", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["alumno", "tipo"],
                condition=models.Q(documento=None, rechazo=""),
                name="solicitud_pendiente_una_vez",
            )
        ]

    def __str__(self):
        return f"{self.tipo} de {self.alumno}"

    @property
    def situacion(self) -> str:
        """No se guarda: sale del rechazo y de su documento."""
        if self.rechazo:
            return "rechazada"
        # Si el documento se canceló, hay que hacer otro.
        if self.documento is None or self.documento.cancelado:
            return "pedida"
        return "lista" if self.documento.pdf_disponible else "por_pagar"
