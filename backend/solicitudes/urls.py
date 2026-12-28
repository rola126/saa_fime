"""Rutas de quien atiende (``solicitudes/``) y del alumno (``portal/``)."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("solicitudes", views.SolicitudViewSet, basename="solicitud-alumno")
urlpatterns = [
    path("portal/", views.PortalInicioView.as_view(), name="portal"),
    path(
        "portal/servicios/",
        views.PortalServiciosView.as_view(),
        name="portal-servicios",
    ),
    path("portal/codigo/", views.PortalCodigoView.as_view(), name="portal-codigo"),
    path("portal/entrar/", views.PortalEntrarView.as_view(), name="portal-entrar"),
    path(
        "portal/contrasena/",
        views.PortalContrasenaView.as_view(),
        name="portal-contrasena",
    ),
    path("portal/salir/", views.PortalSalirView.as_view(), name="portal-salir"),
    path("portal/pedir/", views.PortalPedirView.as_view(), name="portal-pedir"),
    path(
        "portal/encuesta/",
        views.PortalEncuestaView.as_view(),
        name="portal-encuesta",
    ),
    path(
        "portal/encuesta/apuntarse/",
        views.PortalApuntarseView.as_view(),
        name="portal-apuntarse",
    ),
    path("portal/ficha/", views.PortalFichaView.as_view(), name="portal-ficha"),
    path("portal/cuenta/", views.PortalCuentaView.as_view(), name="portal-cuenta"),
    path(
        "portal/documentos/<str:codigo>/",
        views.PortalDocumentoView.as_view(),
        name="portal-documento",
    ),
    path(
        "portal/equipo/<int:pk>/",
        views.EquipoPortalView.as_view(),
        name="portal-equipo",
    ),
    path(
        "portal/reportar-falla/",
        views.ReportarFallaPortalView.as_view(),
        name="portal-reportar-falla",
    ),
    *router.urls,
]
