"""Rutas del módulo de oficios y minutas."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("series", views.SerieOficioViewSet, basename="oficio-serie")
router.register("oficios", views.OficioViewSet, basename="oficio")
router.register("minutas", views.MinutaViewSet, basename="minuta")
router.register("acuerdos", views.AcuerdoViewSet, basename="acuerdo")

urlpatterns = [
    path("resumen/", views.ResumenOficiosView.as_view(), name="oficios-resumen"),
    path("opciones/", views.OpcionesOficiosView.as_view(), name="oficios-opciones"),
    *router.urls,
]
