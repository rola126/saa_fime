"""Rutas de la API bajo ``/api/evidencias/``."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("", views.EvidenciaViewSet, basename="evidencia")

urlpatterns = [
    path("mio/", views.ExpedienteView.as_view(), name="mis-evidencias"),
    path("todos/", views.TodosView.as_view(), name="evidencias-de-todos"),
    path("ptc/", views.QuienesView.as_view(), name="quienes-son-ptc"),
    path("carpeta/<slug:clave>/", views.CarpetaView.as_view(), name="carpeta-de-ptc"),
    path("", include(router.urls)),
]
