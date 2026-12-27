"""Configuración de la app Atención."""

from django.apps import AppConfig


class AtencionConfig(AppConfig):
    """App de dudas, quejas y sugerencias."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "atencion"
    verbose_name = "Atención"
