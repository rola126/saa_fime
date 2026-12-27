"""Rutas del módulo de laboratorios."""

from rest_framework.routers import SimpleRouter

from .views import MaterialViewSet, PrestamoViewSet

router = SimpleRouter()
router.register("material", MaterialViewSet, basename="material-lab")
router.register("prestamos", PrestamoViewSet, basename="prestamo-lab")
urlpatterns = router.urls
