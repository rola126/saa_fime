"""Rutas de materias y horarios."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (
    DocentesView,
    EquivalentesView,
    GrupoViewSet,
    MateriaViewSet,
    PeriodosView,
)

router = SimpleRouter()
router.register("materias", MateriaViewSet, basename="materia")
router.register("grupos", GrupoViewSet, basename="grupo-escolar")
urlpatterns = [
    path("periodos/", PeriodosView.as_view(), name="periodos"),
    path("docentes/", DocentesView.as_view(), name="docentes"),
    path("equivalentes/", EquivalentesView.as_view(), name="equivalentes"),
    *router.urls,
]
