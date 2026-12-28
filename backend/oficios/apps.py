"""Configuración de la app de oficios y minutas."""

from django.apps import AppConfig


class OficiosConfig(AppConfig):
    """App de correspondencia oficial, consecutivos, minutas y acuerdos."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "oficios"
    verbose_name = "Oficios y minutas"
