"""Rutas del módulo Badges bajo ``/api/badges/``."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("insignias", views.InsigniaViewSet, basename="badge-insignia")
router.register("credenciales", views.CredencialViewSet, basename="badge-credencial")

urlpatterns = [
    path("resumen/", views.ResumenBadgesView.as_view(), name="badge-resumen"),
    path("opciones/", views.OpcionesBadgesView.as_view(), name="badge-opciones"),
    path(
        "publico/emisor/",
        views.EmisorPublicoView.as_view(),
        name="badge-publico-emisor",
    ),
    path(
        "publico/revocaciones/",
        views.RevocacionesPublicasView.as_view(),
        name="badge-publico-revocaciones",
    ),
    path(
        "publico/insignias/<slug:clave>/",
        views.InsigniaPublicaView.as_view(),
        name="badge-publico-insignia",
    ),
    path(
        "publico/insignias/<slug:clave>/imagen.png",
        views.InsigniaImagenPublicaView.as_view(),
        name="badge-publico-insignia-imagen",
    ),
    path(
        "publico/credenciales/<str:codigo>/",
        views.CredencialJsonPublicaView.as_view(),
        name="badge-publico-credencial-json",
    ),
    path(
        "publico/credenciales/<str:codigo>/jwt/",
        views.CredencialJwtPublicaView.as_view(),
        name="badge-publico-credencial-jwt",
    ),
    path(
        "publico/credenciales/<str:codigo>/imagen.png",
        views.CredencialImagenPublicaView.as_view(),
        name="badge-publico-credencial-imagen",
    ),
    path(
        "publico/credenciales/<str:codigo>/pdf/",
        views.CredencialPdfPublicaView.as_view(),
        name="badge-publico-credencial-pdf",
    ),
    path(
        "publico/verificar/<str:codigo>/",
        views.VerificarCredencialPublicaView.as_view(),
        name="badge-publico-verificar",
    ),
    path(
        "publico/verificar-archivo/",
        views.VerificarArchivoPublicoView.as_view(),
        name="badge-publico-verificar-archivo",
    ),
    path("", include(router.urls)),
]
