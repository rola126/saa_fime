"""Configuración de la app Tablero."""

from django.apps import AppConfig


class TableroConfig(AppConfig):
    """App de indicadores ejecutivos para la dirección."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "tablero"
    verbose_name = "Tablero"
