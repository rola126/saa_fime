"""Permisos de la API."""

from rest_framework.permissions import BasePermission

from .models import permisos_de


class EsAdministrador(BasePermission):
    """Solo usuarios con rol de administrador (`is_staff`)."""

    message = "Solo el administrador puede realizar esta acción."

    def has_permission(self, request, view) -> bool:
        """Permite el acceso únicamente a administradores autenticados."""
        return bool(
            request.user and request.user.is_authenticated and request.user.is_staff
        )


class PuedeCancelar(BasePermission):
    """El administrador o un perfil con permiso para cancelar."""

    message = "Tu perfil no permite cancelar documentos."

    def has_permission(self, request, view) -> bool:
        """Lo decide el perfil del usuario."""
        usuario = request.user
        return usuario.is_authenticated and permisos_de(usuario).puede_cancelar


class PuedeVerReportes(BasePermission):
    """El administrador o un perfil con permiso para ver reportes."""

    message = "Tu perfil no permite ver reportes."

    def has_permission(self, request, view) -> bool:
        """Lo decide el perfil del usuario."""
        usuario = request.user
        return usuario.is_authenticated and permisos_de(usuario).ve_reportes
