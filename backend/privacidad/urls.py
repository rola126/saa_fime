"""Rutas de protección de datos."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("peticiones", views.PeticionViewSet, basename="peticion")
urlpatterns = [
    path("aviso/", views.AvisoPublicoView.as_view(), name="aviso-publico"),
    path("avisos/", views.AvisoView.as_view(), name="aviso-privacidad"),
    path("mis-datos/", views.MisDatosView.as_view(), name="mis-datos"),
    path("mis-datos/enterado/", views.EnteradoView.as_view(), name="mis-datos-aviso"),
    path("mis-datos/excel/", views.MiExpedienteView.as_view(), name="mis-datos-excel"),
    *router.urls,
]
