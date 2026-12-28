"""Configuración de la app de actividades extracurriculares."""

from django.apps import AppConfig


class ExtracurricularesConfig(AppConfig):
    """App de actividades extracurriculares, asistencias y liberación AE1-AE6."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "extracurriculares"
    verbose_name = "Actividades extracurriculares"
