"""Panel de administración: usuarios, plantillas y consulta de documentos."""

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group
from django.utils import timezone

from .models import (
    Alumno,
    CampoTipo,
    CargaPadron,
    Carrera,
    Documento,
    Empleado,
    PlanEstudios,
    TipoDocumento,
)

admin.site.site_header = "Sistema FIME · Administración"
admin.site.site_title = "Administración · Sistema FIME"
admin.site.index_title = "Usuarios, catálogos y documentos"


class PlanInline(admin.TabularInline):
    """Planes de estudios de la carrera, cada uno con su duración."""

    model = PlanEstudios
    extra = 1


@admin.register(Carrera)
class CarreraAdmin(admin.ModelAdmin):
    """Catálogo de carreras y sus planes de estudios."""

    list_display = ("siglas", "nombre", "activa")
    list_filter = ("activa",)
    search_fields = ("nombre", "siglas")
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
    verbose_name = "campo del documento"
    verbose_name_plural = "campos del documento (lo que se captura al emitir)"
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
    list_filter = ("activo", "lleva_pago", "formato")
    search_fields = ("nombre",)
    fieldsets = (
        ("Documento", {"fields": ("nombre", "numero", "formato", "activo")}),
        ("Texto de la hoja", {"fields": ("cuerpo",)}),
        (
            "Folio y firma",
            {"fields": ("folio_prefijo", "puesto_firmante")},
        ),
        (
            "Reglas",
            {
                "fields": (
                    "lleva_pago",
                    "acepta_planes_inactivos",
                    "para_bajas",
                    "sin_adeudos",
                )
            },
        ),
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

    list_display = ("matricula", "nombre", "carrera", "plan", "estatus", "estado")
    list_filter = ("estado", "carrera", "estatus")
    search_fields = ("matricula", "nombre")

    def save_model(self, request, obj, form, change):
        """Si aquí se le cambia el estado, también queda qué día."""
        if change and "estado" in form.changed_data:
            obj.cambio = timezone.localdate()
        super().save_model(request, obj, form, change)


@admin.register(Empleado)
class EmpleadoAdmin(admin.ModelAdmin):
    """Para corregir o borrar a un empleado; se cargan con el machote."""

    list_display = ("expediente", "nombre", "puesto", "fecha_ingreso")
    search_fields = ("expediente", "nombre", "puesto")


@admin.register(CargaPadron)
class CargaPadronAdmin(admin.ModelAdmin):
    """Bitácora de las cargas del padrón; solo consulta."""

    list_display = (
        "fecha", "ciclo", "archivo", "usuario", "nuevos", "actualizados",
        "reactivados", "desactivados",
    )  # fmt: skip

    def has_add_permission(self, request):
        """Las cargas se hacen desde Administración → Alumnos."""
        return False

    def has_change_permission(self, request, obj=None):
        """Es una bitácora: no se edita."""
        return False

    def has_delete_permission(self, request, obj=None):
        """Es una bitácora: no se borra."""
        return False


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    """Solo lectura: los documentos emitidos no se editan, se cancelan."""

    list_display = (
        "folio",
        "tipo",
        "alumno",
        "estado_pago",
        "emitido_por",
        "fecha",
        "cancelado",
    )
    list_filter = ("tipo", "estado_pago", "cancelado", "emitido_por")
    list_select_related = ("tipo", "alumno", "emitido_por")
    date_hierarchy = "fecha"
    ordering = ("-fecha",)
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


admin.site.unregister(get_user_model())
admin.site.unregister(Group)  # los permisos por grupo no se usan: solo hay dos roles


class RolFilter(admin.SimpleListFilter):
    """Filtra usuarios por rol, con las palabras del sistema."""

    title = "rol"
    parameter_name = "rol"

    def lookups(self, request, model_admin):
        """Los dos roles que existen."""
        return [("administrador", "Administrador"), ("secretaria", "Personal")]

    def queryset(self, request, queryset):
        """Administrador = ``is_staff``."""
        if self.value() == "administrador":
            return queryset.filter(is_staff=True)
        if self.value() == "secretaria":
            return queryset.filter(is_staff=False)
        return queryset


@admin.register(get_user_model())
class UsuarioAdmin(UserAdmin):
    """Usuarios del sistema: administradores y secretarias.

    El rol «Administrador» es ``is_staff`` (así lo usa la API y la pantalla). Para que
    un administrador también pueda trabajar en este panel, al guardar se le da el
    mismo valor a ``is_superuser``; no hay permisos sueltos que repartir.
    """

    list_display = (
        "username",
        "first_name",
        "last_name",
        "email",
        "rol",
        "is_active",
        "last_login",
    )
    list_filter = (RolFilter, "is_active")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Datos", {"fields": ("first_name", "last_name", "email")}),
        ("Rol y acceso", {"fields": ("is_staff", "is_active")}),
    )

    @admin.display(description="Rol", ordering="is_staff")
    def rol(self, obj):
        """Administrador o secretaria, como en el resto del sistema."""
        return "Administrador" if obj.is_staff else "Personal"

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        """Nombres y ayudas con el vocabulario del sistema, no el de Django."""
        campo = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "is_staff":
            campo.label = "Administrador"
            campo.help_text = (
                "Marcado: administra el sistema (usuarios, catálogos, cancelar y ver "
                "todos los documentos). Sin marcar: secretaria, con los permisos que "
                "se le dejen en la app."
            )
        elif db_field.name == "is_active":
            campo.help_text = (
                "Desmarca en lugar de borrar: así se conserva quién emitió cada "
                "documento y la persona ya no puede entrar."
            )
        return campo

    def save_model(self, request, obj, form, change):
        """Administrador = ``is_staff`` y ``is_superuser`` juntos."""
        obj.is_superuser = obj.is_staff
        super().save_model(request, obj, form, change)
