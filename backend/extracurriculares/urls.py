"""Rutas del módulo de actividades extracurriculares."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("areas", views.AreaAEViewSet, basename="ae-area")
router.register("actividades", views.ActividadAEViewSet, basename="ae-actividad")

urlpatterns = [
    path("resumen/", views.ResumenAEView.as_view(), name="ae-resumen"),
    path("personas/", views.PersonasAEView.as_view(), name="ae-personas"),
    path(
        "candidatos/",
        views.CandidatosLiberacionView.as_view(),
        name="ae-candidatos",
    ),
    path("liberar/", views.LiberarAEView.as_view(), name="ae-liberar"),
    path(
        "liberaciones/",
        views.LiberacionesHistorialView.as_view(),
        name="ae-liberaciones",
    ),
    path(
        "liberaciones/<int:pk>/pdf/",
        views.LiberacionPdfView.as_view(),
        name="ae-liberacion-pdf",
    ),
    path("avance/", views.AvanceAEView.as_view(), name="ae-avance"),
    path("avance.xlsx", views.AvanceAEExcelView.as_view(), name="ae-avance-excel"),
    path("rezago/", views.RezagoAEView.as_view(), name="ae-rezago"),
    path("rezago.xlsx", views.RezagoAEExcelView.as_view(), name="ae-rezago-excel"),
    path(
        "portal/inscribirse/",
        views.PortalInscribirseAEView.as_view(),
        name="ae-portal-inscribirse",
    ),
    path(
        "portal/cancelar-inscripcion/",
        views.PortalCancelarInscripcionAEView.as_view(),
        name="ae-portal-cancelar",
    ),
    path(
        "portal/liberaciones/<int:pk>/pdf/",
        views.PortalConstanciaAEView.as_view(),
        name="ae-portal-constancia",
    ),
    path(
        "portal/actividades/<int:pk>/programa/",
        views.PortalProgramaAEView.as_view(),
        name="ae-portal-programa",
    ),
    *router.urls,
]
