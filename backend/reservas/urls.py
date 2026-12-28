"""Rutas de la API bajo ``/api/reservas/``."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("recursos", views.RecursoViewSet, basename="reserva-recurso")
router.register("reservas", views.ReservaViewSet, basename="reserva")

urlpatterns = [
    path("resumen/", views.ResumenReservasView.as_view(), name="reserva-resumen"),
    path("opciones/", views.OpcionesReservasView.as_view(), name="reserva-opciones"),
    path(
        "disponibilidad/",
        views.DisponibilidadView.as_view(),
        name="reserva-disponibilidad",
    ),
    path("", include(router.urls)),
]
