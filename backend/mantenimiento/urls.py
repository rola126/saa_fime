"""Rutas de mantenimiento."""

from rest_framework.routers import SimpleRouter

from .views import SolicitudViewSet

router = SimpleRouter()
router.register("", SolicitudViewSet, basename="solicitud")
urlpatterns = router.urls
