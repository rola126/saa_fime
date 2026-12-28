"""Autenticación dual del aula de cursos (alumnos y externos).

Las cuentas externas viven separadas del personal y NO abren ``/api/portal/``.
"""

import logging
import secrets
from datetime import datetime, timedelta
from threading import Thread

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError

from constancias.models import Alumno
from pagos.models import Tercero
from solicitudes.models import Cuenta

from .models import CodigoRecuperacionCurso, CuentaExterna, _nuevo_sello

SESION_EXTERNA = 2 * 60 * 60  # 2 horas en segundos
VIGENCIA_RECUPERACION = timedelta(minutes=30)
VIGENCIA_VENTANILLA = timedelta(hours=24)
INTENTOS_RECUPERACION = 5

log = logging.getLogger(__name__)


def _huella_recuperacion(cuenta: CuentaExterna, codigo: str) -> str:
    """Hash con clave del servidor para no guardar el código en texto plano."""
    sal = f"cursos.recuperar.{cuenta.pk}"
    return salted_hmac(sal, codigo, algorithm="sha256").hexdigest()


def validar_contrasena_externa(contrasena: str) -> str:
    """Exige al menos 8 caracteres y que no sean solo números."""
    limpia = contrasena or ""
    if len(limpia) < 8:  # noqa: PLR2004
        raise ValidationError(
            {"contrasena": "La contraseña debe tener al menos 8 caracteres."}
        )
    if limpia.isdigit():
        raise ValidationError(
            {"contrasena": "La contraseña no puede ser únicamente números."}
        )
    return limpia


def registrar_externo(
    *, nombre: str, correo: str, contrasena: str, telefono: str = ""
) -> CuentaExterna:
    """Crea una cuenta externa y la vincula con un registro de ``pagos.Tercero``."""
    nombre_limpio = (nombre or "").strip()
    correo_limpio = (correo or "").strip().lower()
    telefono_limpio = (telefono or "").strip()[:30]
    if not nombre_limpio:
        raise ValidationError({"nombre": "Escribe tu nombre completo."})
    if not correo_limpio:
        raise ValidationError({"correo": "Escribe tu correo electrónico."})
    validar_contrasena_externa(contrasena)
    if CuentaExterna.objects.filter(correo__iexact=correo_limpio).exists():
        raise ValidationError(
            {"correo": "Ya existe una cuenta registrada con ese correo."}
        )
    tercero = Tercero.objects.filter(nombre__iexact=nombre_limpio).first()
    if tercero is None:
        tercero = Tercero.objects.create(
            nombre=nombre_limpio[:200],
            correo=correo_limpio,
            telefono=telefono_limpio,
        )
    return CuentaExterna.objects.create(
        tercero=tercero,
        correo=correo_limpio,
        nombre=nombre_limpio[:200],
        telefono=telefono_limpio,
        contrasena=make_password(contrasena),
        sello=_nuevo_sello(),
    )


def generar_codigo_recuperacion(
    cuenta: CuentaExterna, *, vigencia: timedelta = VIGENCIA_RECUPERACION
) -> tuple[str, datetime]:
    """Genera un código de 8 dígitos y reemplaza cualquier código previo."""
    codigo = f"{secrets.randbelow(10**8):08d}"
    vence = timezone.now() + vigencia
    CodigoRecuperacionCurso.objects.update_or_create(
        cuenta=cuenta,
        defaults={
            "huella": _huella_recuperacion(cuenta, codigo),
            "vence": vence,
            "intentos": 0,
        },
    )
    return codigo, vence


def _enviar_correo_recuperacion(correo: str, codigo: str) -> None:
    try:
        minutos = int(VIGENCIA_RECUPERACION.total_seconds() // 60)
        send_mail(
            "Código para recuperar tu acceso a Cursos FIME",
            f"Tu código de recuperación es {codigo}\n\n"
            f"Dura {minutos} minutos y sirve una sola vez. "
            "No lo compartas. Si no lo pediste, ignora este correo.",
            None,
            [correo],
        )
    except Exception:
        log.exception("No se pudo enviar código de recuperación de cursos")


def mandar_codigo_recuperacion(correo: str) -> None:
    """Envía el código por correo si la cuenta existe y el correo está activo."""
    correo_limpio = (correo or "").strip().lower()
    cuenta = CuentaExterna.objects.filter(
        correo__iexact=correo_limpio, activa=True
    ).first()
    if cuenta is None or not settings.CORREO_ACTIVO:
        return
    codigo, _ = generar_codigo_recuperacion(cuenta)
    Thread(target=_enviar_correo_recuperacion, args=(cuenta.correo, codigo)).start()


def restablecer_contrasena_externa(
    *, correo: str, codigo: str, nueva_contrasena: str
) -> CuentaExterna:
    """Valida código temporal en tiempo constante, cambia clave y rota ``sello``."""
    validar_contrasena_externa(nueva_contrasena)
    correo_limpio = (correo or "").strip().lower()
    codigo_limpio = (codigo or "").strip()
    vigentes = CodigoRecuperacionCurso.objects.filter(
        cuenta__correo__iexact=correo_limpio,
        cuenta__activa=True,
        vence__gt=timezone.now(),
    )
    if not vigentes.filter(intentos__lt=INTENTOS_RECUPERACION).update(
        intentos=F("intentos") + 1
    ):
        raise ValidationError({"codigo": "El código no es válido o ya venció."})
    registro = vigentes.select_related("cuenta").first()
    if registro is None or not constant_time_compare(
        registro.huella, _huella_recuperacion(registro.cuenta, codigo_limpio)
    ):
        raise ValidationError({"codigo": "El código no es válido o ya venció."})
    gastado, _ = CodigoRecuperacionCurso.objects.filter(
        pk=registro.pk, huella=registro.huella
    ).delete()
    if not gastado:
        raise ValidationError({"codigo": "El código no es válido o ya venció."})
    cuenta = registro.cuenta
    cuenta.contrasena = make_password(nueva_contrasena)
    cuenta.sello = _nuevo_sello()
    cuenta.save(update_fields=["contrasena", "sello", "actualizada"])
    return cuenta


def cambiar_contrasena_externa(
    cuenta: CuentaExterna, *, actual: str, nueva: str, request
) -> CuentaExterna:
    """Actualiza la contraseña autenticada y rota ``sello`` conservando la sesión."""
    if not check_password(actual or "", cuenta.contrasena):
        raise ValidationError(
            {"contrasena_actual": "La contraseña actual no coincide."}
        )
    validar_contrasena_externa(nueva)
    cuenta.contrasena = make_password(nueva)
    cuenta.sello = _nuevo_sello()
    cuenta.save(update_fields=["contrasena", "sello", "actualizada"])
    request.session["sello_curso"] = cuenta.sello
    return cuenta


def autenticar_externo(correo: str, contrasena: str) -> CuentaExterna | None:
    """Valida credenciales de una cuenta externa en tiempo constante."""
    correo_limpio = (correo or "").strip().lower()
    cuenta = (
        CuentaExterna.objects.select_related("tercero")
        .filter(correo__iexact=correo_limpio, activa=True)
        .first()
    )
    if cuenta is None:
        make_password(contrasena or "")
        return None
    return cuenta if check_password(contrasena or "", cuenta.contrasena) else None


def iniciar_sesion_externa(request, cuenta: CuentaExterna) -> None:
    """Inicia sesión en el aula con cookie HttpOnly sin abrir ``/api/portal/``."""
    request.session.clear_expired()
    request.session.flush()
    request.session["cuenta_curso"] = cuenta.pk
    request.session["sello_curso"] = cuenta.sello
    request.session.set_expiry(SESION_EXTERNA)


def cerrar_sesion_aula(request) -> None:
    """Cierra únicamente la sesión actual del navegador."""
    request.session.flush()


def participante_de(user) -> tuple[Alumno | None, CuentaExterna | None]:
    """Devuelve ``(alumno, cuenta_externa)`` según la sesión activa del aula."""
    if isinstance(user, Cuenta):
        return user.alumno, None
    if isinstance(user, CuentaExterna):
        return None, user
    return None, None


class SesionDeEstudianteCurso(SessionAuthentication):
    """Acepta sesión de alumno (``Cuenta``) o externa (``CuentaExterna``)."""

    def authenticate(self, request):
        """Valida CSRF y verifica el sello de la sesión activa."""
        self.enforce_csrf(request)
        pk_externa = request.session.get("cuenta_curso")
        if pk_externa:
            cuenta_ext = (
                CuentaExterna.objects.select_related("tercero")
                .filter(pk=pk_externa, activa=True)
                .first()
            )
            if cuenta_ext is not None and constant_time_compare(
                request.session.get("sello_curso", ""), cuenta_ext.sello
            ):
                return cuenta_ext, None
            return None

        pk_alumno = request.session.get("cuenta")
        if pk_alumno:
            cuenta = (
                Cuenta.objects.select_related("alumno").filter(pk=pk_alumno).first()
            )
            if cuenta is not None and constant_time_compare(
                request.session.get("sello", ""), cuenta.sello
            ):
                return cuenta, None
        return None

    def authenticate_header(self, request):
        """Devuelve 401 en lugar de 403 cuando no hay sesión."""
        return "Session"
