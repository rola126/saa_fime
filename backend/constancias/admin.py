"""Panel de administración: usuarios, plantillas y consulta de documentos."""

from django.contrib import admin

from .models import Alumno, CampoTipo, Carrera, Documento, TipoDocumento


@admin.register(Carrera)
class CarreraAdmin(admin.ModelAdmin):
    """Catálogo de carreras y su duración en semestres."""

    list_display = ("nombre", "duracion_semestres", "activa")
    list_filter = ("activa",)


class CampoInline(admin.TabularInline):
    """Campos propios que se piden al emitir este tipo de documento."""

    model = CampoTipo
    extra = 1


@admin.register(TipoDocumento)
class TipoAdmin(admin.ModelAdmin):
    """Alta y edición de plantillas de documento."""

    list_display = ("nombre", "costo", "activo")
    inlines = [CampoInline]


@admin.register(Alumno)
class AlumnoAdmin(admin.ModelAdmin):
    """Consulta de alumnos."""

    list_display = ("matricula", "nombre", "carrera")
    search_fields = ("matricula", "nombre")


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    """Solo lectura: los documentos firmados no se editan, se cancelan."""

    list_display = (
        "folio",
        "tipo",
        "alumno",
        "estado_pago",
        "monto",
        "fecha",
        "cancelado",
    )
    list_filter = ("tipo", "estado_pago", "cancelado")
    search_fields = ("folio", "alumno__nombre", "alumno__matricula")

    def has_add_permission(self, request):
        """No se crean documentos desde el panel."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Los documentos firmados nunca se borran."""
        return False

    def get_readonly_fields(self, request, obj=None):
        """Todos los campos son de solo lectura."""
        return [f.name for f in self.model._meta.fields]  # noqa: SLF001
