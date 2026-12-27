"""Configuración de la app de capacitación y certificaciones del personal."""

from django.apps import AppConfig


class CapacitacionConfig(AppConfig):
    """Cursos, certificaciones, PRODEP/SNI y seguridad del personal."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "capacitacion"
    verbose_name = "Capacitación y certificaciones"
