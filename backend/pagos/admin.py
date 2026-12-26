"""Pagos en el panel avanzado: solo se consultan, se mueven en el sistema."""

from django.contrib import admin

from .models import Ficha, Pago


class SoloLectura(admin.ModelAdmin):
    """Lo de dinero no se captura, cambia ni borra desde el panel."""

    def has_add_permission(self, request):
        """No se crea aquí."""
        return False

    def has_change_permission(self, request, obj=None):
        """No se edita aquí."""
        return False

    def has_delete_permission(self, request, obj=None):
        """No se borra."""
        return False


@admin.register(Ficha)
class FichaAdmin(SoloLectura):
    """Las fichas entregadas."""

    list_display = ("referencia", "alumno", "concepto", "monto", "creada", "vence")
    list_filter = ("concepto",)
    list_select_related = ("alumno", "concepto")
    search_fields = ("referencia", "alumno__matricula", "alumno__nombre")


@admin.register(Pago)
class PagoAdmin(SoloLectura):
    """Los pagos validados, también los anulados."""

    list_display = ("ficha", "fecha", "monto", "clave", "confirmado_por", "anulado")
    list_filter = ("fecha",)
    list_select_related = ("ficha", "confirmado_por")
    search_fields = ("ficha__referencia", "clave")
