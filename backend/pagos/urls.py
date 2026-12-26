"""Rutas de pagos."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AlumnoView, AvisoView, ConceptoViewSet, FichaViewSet

router = SimpleRouter()
router.register("conceptos", ConceptoViewSet, basename="concepto")
router.register("fichas", FichaViewSet, basename="ficha")
urlpatterns = [
    path("alumnos/<str:matricula>/", AlumnoView.as_view(), name="pagos-alumno"),
    path("avisos/<str:codigo>/", AvisoView.as_view(), name="pagos-aviso"),
    *router.urls,
]
