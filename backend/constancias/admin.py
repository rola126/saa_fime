"""Panel de administración: usuarios, plantillas y consulta de documentos."""

from django.contrib import admin

from .models import (
    Alumno,
    CampoTipo,
    Carrera,
    Documento,
    PlanEstudios,
    TipoDocumento,
)


class PlanInline(admin.TabularInline):
    """Planes de estudios de la carrera, cada uno con su duración."""

    model = PlanEstudios
    extra = 1


@admin.register(Carrera)
class CarreraAdmin(admin.ModelAdmin):
    """Catálogo de carreras y sus planes de estudios."""

    list_display = ("siglas", "nombre", "activa")
    list_filter = ("activa",)
    inlines = [PlanInline]


@admin.register(PlanEstudios)
class PlanAdmin(admin.ModelAdmin):
    """Planes de estudios: aquí se desactivan los que ya no tienen alumnos."""

    list_display = ("carrera", "clave", "duracion_semestres", "activo")
    list_filter = ("activo", "carrera")
    list_editable = ("activo",)
    actions = ("desactivar", "activar")

    @admin.action(description="Marcar como inactivos (ya sin alumnos)")
    def desactivar(self, request, queryset):
        """Oculta los planes de la lista de la secretaria."""
        n = queryset.update(activo=False)
        self.message_user(request, f"{n} plan(es) desactivado(s).")

    @admin.action(description="Marcar como activos")
    def activar(self, request, queryset):
        """Vuelve a mostrar los planes seleccionados."""
        n = queryset.update(activo=True)
        self.message_user(request, f"{n} plan(es) activado(s).")


class CampoInline(admin.TabularInline):
    """Campos propios que se piden al emitir este tipo de documento."""

    model = CampoTipo
    extra = 1


@admin.register(TipoDocumento)
class TipoAdmin(admin.ModelAdmin):
    """Alta y edición de plantillas de documento."""

    list_display = (
        "clave",
        "nombre",
        "formato",
        "folio_prefijo",
        "lleva_pago",
        "activo",
    )
    inlines = [CampoInline]

    @admin.display(description="Clave", ordering="numero")
    def clave(self, obj):
        """Número de tipo con dos dígitos."""
        return obj.clave

    def get_readonly_fields(self, request, obj=None):
        """El número de un tipo con documentos emitidos queda fijo."""
        if obj and obj.documento_set.exists():
            return ("numero",)
        return ()


@admin.register(Alumno)
class AlumnoAdmin(admin.ModelAdmin):
    """Consulta de alumnos."""

    list_display = ("matricula", "nombre", "carrera")
    search_fields = ("matricula", "nombre")


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    """Solo lectura: los documentos emitidos no se editan, se cancelan."""

    list_display = (
        "folio",
        "tipo",
        "alumno",
        "estado_pago",
        "fecha",
        "cancelado",
    )
    list_filter = ("tipo", "estado_pago", "cancelado")
    search_fields = ("folio", "codigo", "alumno__nombre", "alumno__matricula")

    def has_add_permission(self, request):
        """No se crean documentos desde el panel."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Los documentos emitidos nunca se borran."""
        return False

    def get_readonly_fields(self, request, obj=None):
        """Todos los campos son de solo lectura."""
        return [f.name for f in self.model._meta.fields]  # noqa: SLF001
