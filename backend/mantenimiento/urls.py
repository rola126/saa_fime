"""Rutas de mantenimiento."""

from rest_framework.routers import SimpleRouter

from .views import EquipoViewSet, InsumoViewSet, RutinaViewSet, SolicitudViewSet

router = SimpleRouter()
router.register("equipos", EquipoViewSet, basename="equipo")
router.register("insumos", InsumoViewSet, basename="insumo")
router.register("rutinas", RutinaViewSet, basename="rutina")
router.register("", SolicitudViewSet, basename="solicitud")
urlpatterns = router.urls
