"""Cuentas de prueba: ninguna nace con permisos, hay que dárselos."""

from django.contrib.auth.models import User

from constancias.models import Permisos


def personal(username, **datos):
    """Quien emite los documentos de alumnos y ve solo los suyos."""
    usuario = User.objects.create_user(username, **{"password": "x", **datos})
    Permisos.objects.create(
        usuario=usuario, usa_tramites=True, todos_los_documentos=True
    )
    return usuario
