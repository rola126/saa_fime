"""Permisos específicos del módulo de Badges."""

from rest_framework.permissions import BasePermission

from constancias.models import permisos_de


class PuedeManejarBadges(BasePermission):
    """Permite crear insignias, emitir, revocar y exportar Excel."""

    message = "No tienes permiso para administrar insignias."

    def has_permission(self, request, view):
        """Administrador o quien tenga ``maneja_badges``."""
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_staff or permisos_de(request.user).maneja_badges)
        )
