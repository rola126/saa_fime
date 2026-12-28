"""Permisos específicos del módulo Cursos y diplomados."""

from rest_framework.permissions import BasePermission

from constancias.models import permisos_de


class PuedeUsarCursos(BasePermission):
    """Permite entrar a consultar cursos e inscritos."""

    message = "No tienes permiso para entrar a Cursos y diplomados."

    def has_permission(self, request, view):
        """Administrador o quien tenga ``usa_cursos`` o ``maneja_cursos``."""
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.is_staff:
            return True
        p = permisos_de(request.user)
        return bool(p.usa_cursos or p.maneja_cursos)


class PuedeManejarCursos(BasePermission):
    """Permite crear/editar cursos, revisar entregas y emitir constancias."""

    message = "No tienes permiso para administrar Cursos y diplomados."

    def has_permission(self, request, view):
        """Administrador o quien tenga ``maneja_cursos``."""
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_staff or permisos_de(request.user).maneja_cursos)
        )


def puede_editar_curso(user, curso) -> bool:
    """Administrador, ``maneja_cursos`` o el instructor asignado al curso."""
    if not (user and user.is_authenticated):
        return False
    if user.is_staff or permisos_de(user).maneja_cursos:
        return True
    return bool(curso.instructor_usuario_id and curso.instructor_usuario_id == user.id)
