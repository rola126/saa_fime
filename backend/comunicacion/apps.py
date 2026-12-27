"""Configuración de la app de calendario interno y avisos oficiales."""

from django.apps import AppConfig


class ComunicacionConfig(AppConfig):
    """Calendario interno FIME y avisos oficiales segmentados."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "comunicacion"
    verbose_name = "Calendario y avisos"
