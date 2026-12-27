"""Rutas de mantenimiento."""

from rest_framework.routers import SimpleRouter

from .views import EquipoViewSet, SolicitudViewSet

router = SimpleRouter()
router.register("equipos", EquipoViewSet, basename="equipo")
router.register("", SolicitudViewSet, basename="solicitud")
urlpatterns = router.urls
