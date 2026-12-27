"""Rutas de compras."""

from rest_framework.routers import SimpleRouter

from .views import (
    OrdenViewSet,
    ProductoViewSet,
    ProveedorViewSet,
    RequisicionViewSet,
    SalidaViewSet,
)

router = SimpleRouter()
router.register("requisiciones", RequisicionViewSet, basename="requisicion")
router.register("ordenes", OrdenViewSet, basename="orden")
router.register("proveedores", ProveedorViewSet, basename="proveedor")
router.register("productos", ProductoViewSet, basename="producto")
router.register("salidas", SalidaViewSet, basename="salida")
urlpatterns = router.urls
