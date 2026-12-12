"""Permisos de la API."""

from rest_framework.permissions import BasePermission


class EsAdministrador(BasePermission):
    """Solo usuarios con rol de administrador (`is_staff`)."""

    message = "Solo el administrador puede realizar esta acción."

    def has_permission(self, request, view) -> bool:
        """Permite el acceso únicamente a administradores autenticados."""
        return bool(
            request.user and request.user.is_authenticated and request.user.is_staff
        )
