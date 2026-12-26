"""Cuentas de alumnos en el panel avanzado: solo para quitarlas."""

from django.contrib import admin

from .models import Cuenta


@admin.register(Cuenta)
class CuentaAdmin(admin.ModelAdmin):
    """Quitarla cierra su sesión; con un código nuevo vuelve a crearla."""

    list_display = ("alumno",)
    search_fields = ("alumno__matricula", "alumno__nombre")
    readonly_fields = ("alumno",)

    def has_add_permission(self, request):
        """La crea el alumno."""
        return False
