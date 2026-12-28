"""Configuración de la app de reservas."""

from django.apps import AppConfig


class ReservasConfig(AppConfig):
    """Metadatos de la app ``reservas``."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "reservas"
    verbose_name = "Reservas de espacios y recursos"
