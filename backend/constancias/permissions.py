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


class ConfiguraTramites(BasePermission):
    """El administrador o quien tiene permiso para configurar Trámites."""

    message = "No tienes permiso para configurar Trámites."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        usuario = request.user
        return usuario.is_authenticated and permisos_de(usuario).configura_tramites


class CambiaCarreras(BasePermission):
    """El administrador, Control Escolar o Secretaría Académica."""

    message = "No tienes permiso para cambiar la carrera de los alumnos."

    def has_permission(self, request, view) -> bool:
        """``/api/gestion/alumnos`` no es de un módulo: aquí se pide también entrar."""
        if not request.user.is_authenticated:
            return False
        permisos = permisos_de(request.user)
        return permisos.usa_tramites and permisos.cambia_carreras


class PuedeCancelar(BasePermission):
    """El administrador o un perfil con permiso para cancelar."""

    message = "Tu perfil no permite cancelar documentos."

    def has_permission(self, request, view) -> bool:
        """Lo decide el perfil del usuario."""
        usuario = request.user
        return usuario.is_authenticated and permisos_de(usuario).puede_cancelar


class PuedeEmitirEmpleados(BasePermission):
    """El administrador o quien tiene permiso para los documentos de empleados."""

    message = "No tienes permiso para los documentos de empleados."

    def has_permission(self, request, view) -> bool:
        """Lo deciden los permisos del usuario."""
        usuario = request.user
        return usuario.is_authenticated and permisos_de(usuario).empleados


class PuedeVerReportes(BasePermission):
    """El administrador o un perfil con permiso para ver reportes."""

    message = "Tu perfil no permite ver reportes."

    def has_permission(self, request, view) -> bool:
        """Lo decide el perfil del usuario."""
        usuario = request.user
        return usuario.is_authenticated and permisos_de(usuario).ve_reportes
