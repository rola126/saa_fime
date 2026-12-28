"""Rutas de la API (prefijo ``/api/``)."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter, SimpleRouter
from rest_framework_simplejwt.views import TokenRefreshView

from acceso.views import BitacoraView, LoginView, ModulosView, ModuloView

from . import busqueda, gestion, views

router = DefaultRouter()
router.register("documentos", views.DocumentoViewSet, basename="documento")
router.register("carreras", views.CarreraViewSet, basename="carrera")
router.register("tipos", views.TipoDocumentoViewSet, basename="tipo")
router.register("alumnos", views.AlumnoViewSet, basename="alumno")
router.register("empleados", views.EmpleadoConsultaViewSet, basename="empleado")

# Gestión desde el sistema (solo administrador): usuarios, carreras, planes y tipos.
gestion_router = SimpleRouter()
gestion_router.register("usuarios", gestion.UsuarioViewSet, basename="gestion-usuario")
gestion_router.register("grupos", gestion.GrupoViewSet, basename="gestion-grupo")
gestion_router.register("carreras", gestion.CarreraViewSet, basename="gestion-carrera")
gestion_router.register("planes", gestion.PlanViewSet, basename="gestion-plan")
gestion_router.register("tipos", gestion.TipoViewSet, basename="gestion-tipo")
gestion_router.register("campos", gestion.CampoViewSet, basename="gestion-campo")
gestion_router.register("alumnos", gestion.AlumnoViewSet, basename="gestion-alumno")
gestion_router.register("puestos", gestion.PuestoViewSet, basename="gestion-puesto")
gestion_router.register(
    "empleados", gestion.EmpleadoViewSet, basename="gestion-empleado"
)
gestion_router.register(
    "vacaciones", gestion.PeriodoVacacionalViewSet, basename="gestion-vacaciones"
)

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="refresh"),
    path("auth/yo/", views.PerfilView.as_view(), name="perfil"),
    path("buscar/", busqueda.BuscarView.as_view(), name="buscar"),
    path(
        "expediente/<str:matricula>/",
        busqueda.ExpedienteAlumnoView.as_view(),
        name="expediente-alumno",
    ),
    path("verificar/<str:codigo>/", views.VerificarView.as_view(), name="verificar"),
    path(
        "verificar/<str:codigo>/foto/",
        views.VerificarFotoView.as_view(),
        name="verificar-foto",
    ),
    path("padron/", views.PadronEstadoView.as_view(), name="padron"),
    path("vacaciones/", views.VacacionesView.as_view(), name="vacaciones"),
    path("reportes/resumen/", views.ReporteResumenView.as_view(), name="reporte"),
    path(
        "reportes/documentos.xlsx",
        views.ReporteExcelView.as_view(),
        name="reporte-excel",
    ),
    path("gestion/arranque/", busqueda.ArranqueView.as_view(), name="gestion-arranque"),
    path("gestion/bitacora/", BitacoraView.as_view(), name="bitacora"),
    path("gestion/modulos/", ModulosView.as_view(), name="modulos"),
    path("gestion/modulos/<str:clave>/", ModuloView.as_view(), name="modulo"),
    path("gestion/", include(gestion_router.urls)),
    path("mantenimiento/", include("mantenimiento.urls")),
    path("pagos/", include("pagos.urls")),
    path("compras/", include("compras.urls")),
    path("horarios/", include("horarios.urls")),
    path("docentes/", include("horarios.urls_docentes")),
    path("privacidad/", include("privacidad.urls")),
    path("laboratorios/", include("laboratorios.urls")),
    path("comunicacion/", include("comunicacion.urls")),
    path("capacitacion/", include("capacitacion.urls")),
    path("atencion/", include("atencion.urls")),
    path("tablero/", include("tablero.urls")),
    path("extracurriculares/", include("extracurriculares.urls")),
    path("oficios/", include("oficios.urls")),
    path("reservas/", include("reservas.urls")),
    path("evidencias/", include("evidencias.urls")),
    path("contabilidad/", include("contabilidad.urls")),
    path("badges/", include("badges.urls")),
    path("cursos/", include("cursos.urls")),
    path("", include("solicitudes.urls")),
    path("", include(router.urls)),
]
