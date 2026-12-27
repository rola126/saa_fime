"""Mantenimiento en el panel avanzado: corregir o borrar un reporte equivocado."""

from django.contrib import admin

from .models import Solicitud


@admin.register(Solicitud)
class SolicitudAdmin(admin.ModelAdmin):
    """El seguimiento se lleva en el sistema; aquí solo se corrige."""

    list_display = ("folio", "titulo", "lugar", "categoria", "urgente", "estado")
    list_filter = ("estado", "categoria", "urgente")
    search_fields = ("titulo", "lugar")
    readonly_fields = ("estado", "responsable", "reportada_por", "equipo", "rutina")

    def has_add_permission(self, request):
        """Se reportan en el sistema, a nombre de quien entró."""
        return False
