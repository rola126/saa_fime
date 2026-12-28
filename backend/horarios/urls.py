"""Rutas de materias y horarios."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (
    DocentesView,
    EquivalentesView,
    GrupoViewSet,
    HorarioView,
    MateriaViewSet,
    PeriodosView,
    SalonViewSet,
)

router = SimpleRouter()
router.register("materias", MateriaViewSet, basename="materia")
router.register("grupos", GrupoViewSet, basename="grupo-escolar")
router.register("salones", SalonViewSet, basename="salon")
urlpatterns = [
    path("periodos/", PeriodosView.as_view(), name="periodos"),
    path("docentes/", DocentesView.as_view(), name="docentes"),
    path("horario/", HorarioView.as_view(), name="horario"),
    path("equivalentes/", EquivalentesView.as_view(), name="equivalentes"),
    *router.urls,
]
