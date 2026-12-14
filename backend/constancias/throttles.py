"""Límites de intentos de inicio de sesión."""

from rest_framework.throttling import SimpleRateThrottle


class LoginPorUsuarioThrottle(SimpleRateThrottle):
    """Limita los intentos contra un mismo usuario, sin importar desde dónde lleguen.

    El límite por IP frena a un atacante aislado; este frena la fuerza bruta repartida
    entre muchas direcciones (o tras un proxy donde todos parecen la misma).
    """

    scope = "login_usuario"

    def get_cache_key(self, request, view):
        """Una cuenta = un contador; sin usuario en la petición no hay qué limitar."""
        datos = request.data
        usuario = datos.get("username") if hasattr(datos, "get") else None
        if not isinstance(usuario, str) or not usuario.strip():
            return None
        ident = usuario.strip().lower()[:150]
        return self.cache_format % {"scope": self.scope, "ident": ident}
