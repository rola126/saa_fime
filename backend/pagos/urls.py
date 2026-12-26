"""Rutas de pagos."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (
    AlumnoView,
    AvisoDocumentoView,
    AvisoView,
    ConceptoViewSet,
    CorteView,
    FichaViewSet,
    HistorialView,
)

router = SimpleRouter()
router.register("conceptos", ConceptoViewSet, basename="concepto")
router.register("fichas", FichaViewSet, basename="ficha")
urlpatterns = [
    path("alumnos/<str:matricula>/", AlumnoView.as_view(), name="pagos-alumno"),
    path("alumnos/<str:matricula>/pagos/", HistorialView.as_view()),
    path("corte/", CorteView.as_view(), name="pagos-corte"),
    path("avisos/<str:codigo>/", AvisoView.as_view(), name="pagos-aviso"),
    path("avisos/<str:codigo>/documento/", AvisoDocumentoView.as_view()),
    *router.urls,
]
