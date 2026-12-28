"""Límites de intentos de inicio de sesión y de envíos por correo."""

from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle


class LoginPorUsuarioThrottle(SimpleRateThrottle):
    """Limita los intentos contra un mismo usuario, sin importar desde dónde lleguen.

    El límite por IP frena a un atacante aislado; este frena la fuerza bruta repartida
    entre muchas direcciones (o tras un proxy donde todos parecen la misma).
    """

    scope = "login_usuario"
    campo = "username"  # con qué se identifica quien entra

    def get_cache_key(self, request, view):
        """Una cuenta = un contador; sin usuario en la petición no hay qué limitar."""
        datos = request.data
        usuario = datos.get(self.campo) if hasattr(datos, "get") else None
        if not isinstance(usuario, str) or not usuario.strip():
            return None
        ident = usuario.strip().lower()[:150]
        return self.cache_format % {"scope": self.scope, "ident": ident}


class CorreoThrottle(UserRateThrottle):
    """Tope de documentos enviados por correo por usuario (frena el uso indebido)."""

    scope = "correo"


class ChecadorThrottle(UserRateThrottle):
    """Por IP, que en la Facultad comparten todos: a las 7:00 checan muchos a la vez."""

    scope = "checador"
