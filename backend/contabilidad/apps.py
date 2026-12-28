"""Configuración de la app de contabilidad."""

from django.apps import AppConfig


class ContabilidadConfig(AppConfig):
    """Metadatos de la app ``contabilidad``."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "contabilidad"
    verbose_name = "Contabilidad de la FIME"
