"""Configuración de la app de laboratorios y préstamos."""

from django.apps import AppConfig


class LaboratoriosConfig(AppConfig):
    """Préstamos de herramienta y equipo de talleres."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "laboratorios"
    verbose_name = "Laboratorios y préstamos"
