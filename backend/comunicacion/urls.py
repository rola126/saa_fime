"""Rutas del módulo de calendario y avisos."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AvisoViewSet, EventoViewSet, PortadaView

router = SimpleRouter()
router.register("eventos", EventoViewSet, basename="evento-calendario")
router.register("avisos", AvisoViewSet, basename="aviso-oficial")
urlpatterns = [
    path("portada/", PortadaView.as_view(), name="comunicacion-portada"),
    *router.urls,
]
