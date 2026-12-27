"""Rutas del módulo de capacitación."""

from rest_framework.routers import SimpleRouter

from .views import RegistroCapacitacionViewSet

router = SimpleRouter()
router.register("registros", RegistroCapacitacionViewSet, basename="capacitacion")
urlpatterns = router.urls
