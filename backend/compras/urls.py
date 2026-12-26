"""Rutas de compras."""

from rest_framework.routers import SimpleRouter

from .views import OrdenViewSet, ProductoViewSet, ProveedorViewSet

router = SimpleRouter()
router.register("ordenes", OrdenViewSet, basename="orden")
router.register("proveedores", ProveedorViewSet, basename="proveedor")
router.register("productos", ProductoViewSet, basename="producto")
urlpatterns = router.urls
