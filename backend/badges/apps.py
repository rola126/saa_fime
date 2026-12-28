"""Configuración de la app de insignias digitales (Open Badges 3.0)."""

from django.apps import AppConfig


class BadgesConfig(AppConfig):
    """App de insignias Open Badges 3.0."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "badges"
    verbose_name = "Badges (Open Badges 3.0)"
