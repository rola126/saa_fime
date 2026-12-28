"""Configuración de la app de evidencias."""

from django.apps import AppConfig


class EvidenciasConfig(AppConfig):
    """Metadatos de la app ``evidencias``."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "evidencias"
    verbose_name = "Evidencias de PTC"
