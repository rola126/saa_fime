"""Rutas de los docentes (``/api/docentes/``): otro módulo, con las mismas tablas."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import CoordinaDocentes, DocentesView, PeriodosView
from .views_academias import AcademiaViewSet, MisReunionesView, ReunionViewSet
from .views_armado import DocenciaView, MiHojaView, MiHorarioView
from .views_asistencia import (
    AsistenciaView,
    ChecadorViewSet,
    ChecarView,
    CodigoDelChecadorView,
    DiasDeClaseView,
    JustificacionViewSet,
    MiAsistenciaView,
    MiCelularView,
    MisJustificacionesView,
    PendientesView,
    PorDocenteView,
    RegistroView,
    RelojView,
)
from .views_planeaciones import (
    MisPlaneacionesView,
    PlaneacionesView,
    PlaneacionViewSet,
)

router = SimpleRouter()
router.register("academias", AcademiaViewSet, basename="academia")
router.register("reuniones", ReunionViewSet, basename="reunion")
router.register("checadores", ChecadorViewSet, basename="checador")
router.register("justificaciones", JustificacionViewSet, basename="justificacion")
router.register("planeaciones", PlaneacionViewSet, basename="planeacion")
urlpatterns = [
    path(
        "",
        DocentesView.as_view(permission_classes=[CoordinaDocentes]),
        name="lista-de-docentes",
    ),
    path(
        "periodos/",
        PeriodosView.as_view(permission_classes=[CoordinaDocentes]),
        name="periodos-de-docentes",
    ),
    path("<int:pk>/", DocenciaView.as_view(), name="docencia"),
    path("mio/", MiHorarioView.as_view(), name="mi-horario"),
    path("mio/hoja/", MiHojaView.as_view(), name="mi-hoja-de-horario"),
    path("mio/planeaciones/", MisPlaneacionesView.as_view(), name="mis-planeaciones"),
    path("mio/reuniones/", MisReunionesView.as_view(), name="mis-reuniones"),
    path("mio/asistencia/", MiAsistenciaView.as_view(), name="mi-asistencia"),
    path("mio/celular/", MiCelularView.as_view(), name="mi-celular"),
    path(
        "mio/justificaciones/",
        MisJustificacionesView.as_view(),
        name="mis-justificaciones",
    ),
    path(
        "mio/justificaciones/<int:pk>/",
        MisJustificacionesView.as_view(),
        name="mi-justificacion",
    ),
    path("checar/", ChecarView.as_view(), name="checar"),
    path("checar/codigo/", CodigoDelChecadorView.as_view(), name="checar-codigo"),
    path("asistencia/", AsistenciaView.as_view(), name="asistencia"),
    path("asistencia/dias/", DiasDeClaseView.as_view(), name="asistencia-dias"),
    path("asistencia/docentes/", PorDocenteView.as_view(), name="asistencia-docentes"),
    path("asistencia/pendientes/", PendientesView.as_view(), name="pendientes"),
    path("asistencia/reloj/", RelojView.as_view(), name="asistencia-reloj"),
    path(
        "asistencia/registros/<int:pk>/",
        RegistroView.as_view(),
        name="asistencia-registro",
    ),
    path("planeaciones/", PlaneacionesView.as_view(), name="planeaciones"),
    *router.urls,
]
