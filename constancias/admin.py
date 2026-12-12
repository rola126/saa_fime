from django.contrib import admin

from .models import Alumno, Documento, TipoDocumento


@admin.register(TipoDocumento)
class TipoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "costo", "activo")


@admin.register(Alumno)
class AlumnoAdmin(admin.ModelAdmin):
    list_display = ("matricula", "nombre", "carrera")
    search_fields = ("matricula", "nombre")


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    """Solo lectura: los documentos firmados no se editan, se cancelan."""
    list_display = ("folio", "tipo", "alumno", "estado_pago", "monto", "fecha", "cancelado")
    list_filter = ("tipo", "estado_pago", "cancelado")
    search_fields = ("folio", "alumno__nombre", "alumno__matricula")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]
