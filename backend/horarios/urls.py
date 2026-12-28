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
from .views_academias import AcademiaViewSet, MisReunionesView, ReunionViewSet
from .views_armado import (
    ArmadoView,
    DocenciaView,
    HojasView,
    MiHojaView,
    MiHorarioView,
    ProyeccionView,
    PublicarView,
    QuitarArmadoView,
    TurnoViewSet,
)
from .views_encuesta import (
    EncuestaView,
    InteresadosView,
    QuitarSinPagarView,
    SeAbreView,
)
from .views_planeaciones import (
    MisPlaneacionesView,
    PlaneacionesView,
    PlaneacionViewSet,
)

router = SimpleRouter()
router.register("materias", MateriaViewSet, basename="materia")
router.register("grupos", GrupoViewSet, basename="grupo-escolar")
router.register("salones", SalonViewSet, basename="salon")
router.register("turnos", TurnoViewSet, basename="turno")
router.register("academias", AcademiaViewSet, basename="academia")
router.register("reuniones", ReunionViewSet, basename="reunion")
router.register("planeaciones", PlaneacionViewSet, basename="planeacion")
urlpatterns = [
    path("periodos/", PeriodosView.as_view(), name="periodos"),
    path("docentes/", DocentesView.as_view(), name="docentes"),
    path("docentes/<int:pk>/", DocenciaView.as_view(), name="docencia"),
    path("horario/", HorarioView.as_view(), name="horario"),
    path("hojas/", HojasView.as_view(), name="hojas-de-horario"),
    path("proyeccion/", ProyeccionView.as_view(), name="proyeccion"),
    path("armado/", ArmadoView.as_view(), name="armado"),
    path("armado/quitar/", QuitarArmadoView.as_view(), name="armado-quitar"),
    path("armado/publicar/", PublicarView.as_view(), name="armado-publicar"),
    path("mio/", MiHorarioView.as_view(), name="mi-horario"),
    path("mio/hoja/", MiHojaView.as_view(), name="mi-hoja-de-horario"),
    path("mio/planeaciones/", MisPlaneacionesView.as_view(), name="mis-planeaciones"),
    path("mio/reuniones/", MisReunionesView.as_view(), name="mis-reuniones"),
    path("planeaciones/", PlaneacionesView.as_view(), name="planeaciones"),
    path("equivalentes/", EquivalentesView.as_view(), name="equivalentes"),
    path("encuesta/", EncuestaView.as_view(), name="encuesta-de-materias"),
    path("encuesta/se-abre/", SeAbreView.as_view(), name="encuesta-se-abre"),
    path(
        "encuesta/sin-pagar/",
        QuitarSinPagarView.as_view(),
        name="encuesta-sin-pagar",
    ),
    path("encuesta/alumnos/", InteresadosView.as_view(), name="encuesta-alumnos"),
    *router.urls,
]
