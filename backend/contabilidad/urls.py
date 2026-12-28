"""Rutas de la API bajo ``/api/contabilidad/``."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("rubros", views.RubroViewSet, basename="contabilidad-rubro")
router.register("centros", views.CentroCostoViewSet, basename="contabilidad-centro")
router.register("gastos", views.GastoDirectoViewSet, basename="contabilidad-gasto")
router.register("cierres", views.CierreMensualViewSet, basename="contabilidad-cierre")

urlpatterns = [
    path(
        "resumen/",
        views.ResumenContabilidadView.as_view(),
        name="contabilidad-resumen",
    ),
    path(
        "estado/",
        views.EstadoFinancieroView.as_view(),
        name="contabilidad-estado",
    ),
    path(
        "estado.pdf",
        views.EstadoFinancieroPdfView.as_view(),
        name="contabilidad-pdf",
    ),
    path(
        "estado.xlsx",
        views.EstadoFinancieroExcelView.as_view(),
        name="contabilidad-excel",
    ),
    path(
        "salidas-libres/",
        views.SalidasLibresView.as_view(),
        name="contabilidad-salidas-libres",
    ),
    path(
        "clasificacion/",
        views.ClasificacionView.as_view(),
        name="contabilidad-clasificacion",
    ),
    path(
        "clasificacion/concepto/",
        views.ClasificarConceptoView.as_view(),
        name="contabilidad-clasificar-concepto",
    ),
    path(
        "clasificacion/orden/",
        views.ClasificarOrdenView.as_view(),
        name="contabilidad-clasificar-orden",
    ),
    path("", include(router.urls)),
]
