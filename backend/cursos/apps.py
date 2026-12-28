"""Configuración de la app Cursos y diplomados."""

from django.apps import AppConfig


class CursosConfig(AppConfig):
    """Registro de la aplicación ``cursos``."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "cursos"
    verbose_name = "Cursos y diplomados"
