"""Registro en el panel /admin/ para Cursos y diplomados."""

from django.contrib import admin

from .models import (
    AsistenciaSesion,
    AvanceLeccion,
    AvisoCurso,
    CodigoRecuperacionCurso,
    CuentaExterna,
    Curso,
    EntregaCurso,
    Evaluacion,
    InscripcionCurso,
    IntentoEvaluacion,
    Leccion,
    MensajeCurso,
    ModuloCurso,
    Pregunta,
    SesionCurso,
)


@admin.register(Curso)
class CursoAdmin(admin.ModelAdmin):
    """Administración básica de cursos."""

    list_display = ("clave", "titulo", "tipo", "modalidad", "publicado", "activo")
    search_fields = ("clave", "titulo", "instructor_nombre")
    list_filter = ("tipo", "modalidad", "publicado", "activo")


admin.site.register(CuentaExterna)
admin.site.register(CodigoRecuperacionCurso)
admin.site.register(ModuloCurso)
admin.site.register(Leccion)
admin.site.register(Evaluacion)
admin.site.register(Pregunta)
admin.site.register(InscripcionCurso)
admin.site.register(AvanceLeccion)
admin.site.register(IntentoEvaluacion)
admin.site.register(EntregaCurso)
admin.site.register(AvisoCurso)
admin.site.register(MensajeCurso)
admin.site.register(SesionCurso)
admin.site.register(AsistenciaSesion)
