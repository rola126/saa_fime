"""Rutas de pagos."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (
    AlumnoView,
    AvisoDocumentoView,
    AvisoView,
    ConceptoViewSet,
    ConciliacionView,
    CorteView,
    DepositoView,
    FichaViewSet,
    HistorialView,
)

router = SimpleRouter()
router.register("conceptos", ConceptoViewSet, basename="concepto")
router.register("fichas", FichaViewSet, basename="ficha")
urlpatterns = [
    path("alumnos/<str:matricula>/", AlumnoView.as_view(), name="pagos-alumno"),
    path("alumnos/<str:matricula>/pagos/", HistorialView.as_view()),
    path("conciliacion/", ConciliacionView.as_view(), name="pagos-conciliacion"),
    path("depositos/<int:pk>/", DepositoView.as_view(), name="pagos-deposito"),
    path("corte/", CorteView.as_view(), name="pagos-corte"),
    path("avisos/<str:codigo>/", AvisoView.as_view(), name="pagos-aviso"),
    path("avisos/<str:codigo>/documento/", AvisoDocumentoView.as_view()),
    *router.urls,
]
