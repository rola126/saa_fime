"""Rutas del módulo Atención (``/api/atencion/``)."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("casos", views.CasoViewSet, basename="atencion-caso")

urlpatterns = [
    path("mis-casos/", views.MisCasosView.as_view(), name="atencion-mis-casos"),
    path(
        "mis-casos/<int:pk>/responder/",
        views.ResponderMiCasoView.as_view(),
        name="atencion-responder-mio",
    ),
    *router.urls,
]
