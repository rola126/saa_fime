"""Rutas de la API (prefijo ``/api/``)."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

router = DefaultRouter()
router.register("documentos", views.DocumentoViewSet, basename="documento")
router.register("carreras", views.CarreraViewSet, basename="carrera")
router.register("tipos", views.TipoDocumentoViewSet, basename="tipo")
router.register("alumnos", views.AlumnoViewSet, basename="alumno")

urlpatterns = [
    path("auth/login/", views.LoginView.as_view(), name="login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="refresh"),
    path("auth/yo/", views.PerfilView.as_view(), name="perfil"),
    path("verificar/<str:codigo>/", views.VerificarView.as_view(), name="verificar"),
    path(
        "verificar/<str:codigo>/foto/",
        views.VerificarFotoView.as_view(),
        name="verificar-foto",
    ),
    path("reportes/resumen/", views.ReporteResumenView.as_view(), name="reporte"),
    path(
        "reportes/documentos.xlsx",
        views.ReporteExcelView.as_view(),
        name="reporte-excel",
    ),
    path("", include(router.urls)),
]
