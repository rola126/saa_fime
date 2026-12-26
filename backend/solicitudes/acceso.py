"""Cómo entra el alumno: con su matrícula y una contraseña que él crea.

Para crearla (o recuperarla) hace falta un código de un solo uso: le llega al correo
del padrón o se lo da una persona en ventanilla. No tiene nada que ver con la entrada
del personal: aquí no hay usuarios ni permisos del sistema.
"""

import logging
import secrets
from datetime import timedelta
from threading import Thread

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from rest_framework.authentication import SessionAuthentication

from constancias.models import Alumno

from .models import CodigoDeEntrada, Cuenta

VIGENCIA = timedelta(minutes=30)
INTENTOS = 5
SESION = 60 * 60  # segundos: suele ser un celular o una computadora prestada

log = logging.getLogger(__name__)


def nuevo_codigo(alumno: Alumno) -> str:
    """Un código de 8 dígitos; solo se guarda su hash y reemplaza al anterior."""
    codigo = f"{secrets.randbelow(10**8):08d}"
    CodigoDeEntrada.objects.update_or_create(
        alumno=alumno,
        defaults={
            "huella": make_password(codigo),
            "vence": timezone.now() + VIGENCIA,
            "intentos": 0,
        },
    )
    return codigo


def _enviar(correo: str, codigo: str) -> None:
    try:
        send_mail(
            "Tu código para la página de alumnos de la FIME",
            f"Tu código para crear tu contraseña es {codigo}\n\n"
            f"Dura {VIGENCIA.seconds // 60} minutos y sirve una sola vez. "
            "No lo compartas. Si no lo pediste, ignora este correo.",
            None,
            [correo],
        )
    except Exception:
        log.exception("No se pudo enviar un código de entrada")


def mandar_codigo(matricula: str) -> None:
    """Al correo del padrón, si lo hay; quien lo pide no sabe si se mandó."""
    alumno = Alumno.objects.filter(matricula=matricula).exclude(correo="").first()
    if alumno is None or not settings.CORREO_ACTIVO:
        make_password("que tarde lo mismo")
        return
    # En otro hilo: la espera del servidor de correo diría qué matrículas existen.
    Thread(target=_enviar, args=(alumno.correo, nuevo_codigo(alumno))).start()


def usar_codigo(matricula: str, codigo: str) -> Alumno | None:
    """El alumno, si el código es el suyo y sigue vigente. Cada llamada cuenta."""
    vigentes = CodigoDeEntrada.objects.filter(
        alumno__matricula=matricula, vence__gt=timezone.now()
    )
    # Se cuenta en la base antes de comparar: ni con muchas peticiones a la vez se pasa
    # del tope.
    if not vigentes.filter(intentos__lt=INTENTOS).update(intentos=F("intentos") + 1):
        make_password(codigo)  # que tarde lo mismo que comparar
        return None
    acceso = vigentes.select_related("alumno").first()
    if acceso is None or not check_password(codigo, acceso.huella):
        return None
    # Solo una petición lo gasta, y solo si no lo reemplazó otro.
    gastado, _ = CodigoDeEntrada.objects.filter(
        pk=acceso.pk, huella=acceso.huella
    ).delete()
    return acceso.alumno if gastado else None


def cuenta_de(matricula: str, contrasena: str) -> Cuenta | None:
    """Su cuenta, si la contraseña es la suya."""
    cuenta = (
        Cuenta.objects.select_related("alumno")
        .filter(alumno__matricula=matricula)
        .first()
    )
    if cuenta is None:
        make_password(contrasena)  # que tarde lo mismo que comparar
        return None
    return cuenta if check_password(contrasena, cuenta.contrasena) else None


def guardar_contrasena(alumno: Alumno, contrasena: str) -> Cuenta:
    """Crea su cuenta o le cambia la contraseña."""
    cuenta, _ = Cuenta.objects.update_or_create(
        alumno=alumno, defaults={"contrasena": make_password(contrasena)}
    )
    return cuenta


def iniciar_sesion(request, cuenta: Cuenta) -> None:
    """Lo deja adentro durante una hora."""
    request.session.clear_expired()
    request.session.flush()
    request.session["cuenta"] = cuenta.pk
    request.session["sello"] = cuenta.sello
    request.session.set_expiry(SESION)


class SesionDeAlumno(SessionAuthentication):
    """Lo reconoce por su cookie, que la página no puede leer, y exige CSRF."""

    def authenticate(self, request):
        """Su cuenta, o ``None`` si no ha entrado o su sesión ya no vale."""
        self.enforce_csrf(request)  # también al entrar, cuando aún no hay sesión
        cuenta = (
            Cuenta.objects.select_related("alumno")
            .filter(pk=request.session.get("cuenta"))
            .first()
        )
        if cuenta is None or not constant_time_compare(
            request.session.get("sello", ""), cuenta.sello
        ):
            return None
        return cuenta, None

    def authenticate_header(self, request):
        """Con esto la API contesta 401, no 403, a quien no ha entrado."""
        return "Session"
