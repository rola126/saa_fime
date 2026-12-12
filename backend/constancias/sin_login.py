"""Modo de desarrollo sin login: todas las peticiones locales entran como admin.

Es TEMPORAL y solo para desarrollo. Se activa con ``AUTH_DISABLED=1`` y exige
``DJANGO_DEBUG=1`` (``config.settings`` se niega a arrancar si no). Además solo
atiende conexiones que vienen de esta misma computadora (loopback): desde otra
máquina de la red la petición sigue necesitando credenciales.
"""

from django.conf import settings
from django.contrib.auth import get_user_model, login
from rest_framework.authentication import BaseAuthentication

NOMBRE_ADMIN = "administrador"
LOOPBACK = {"127.0.0.1", "::1"}


def activo_para(request) -> bool:
    """Indica si el modo sin login aplica a esta petición."""
    return bool(
        settings.AUTH_DISABLED
        and settings.DEBUG
        and request.META.get("REMOTE_ADDR") in LOOPBACK
    )


def usuario_admin():
    """Devuelve (creándolo si falta) el usuario administrador sin contraseña."""
    modelo = get_user_model()
    usuario, creado = modelo.objects.get_or_create(
        username=NOMBRE_ADMIN,
        defaults={"is_staff": True, "is_superuser": True},
    )
    if creado:
        usuario.set_unusable_password()
        usuario.save(update_fields=["password"])
    return usuario


class SinLoginAdmin(BaseAuthentication):
    """Autenticación de la API: entra como administrador si el modo está activo."""

    def authenticate(self, request):
        """Devuelve el administrador, o None para dejar pasar a otros métodos."""
        if not activo_para(request):
            return None
        return usuario_admin(), None

    def authenticate_header(self, request):
        """Fuerza respuestas 401 (no 403) cuando faltan credenciales."""
        return 'Bearer realm="api"'


class SinLoginMiddleware:
    """Inicia sesión como administrador para el panel ``/admin/`` en modo sin login."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """Abre la sesión del administrador si aún no hay usuario autenticado."""
        if not request.user.is_authenticated and activo_para(request):
            login(
                request,
                usuario_admin(),
                backend="django.contrib.auth.backends.ModelBackend",
            )
        return self.get_response(request)
