"""Rutas de pagos."""

from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import (
    AlumnoView,
    AuditoriaZipView,
    AvisoDocumentoView,
    AvisoFichaView,
    AvisoReciboView,
    AvisoRevisionView,
    AvisoView,
    ConceptoViewSet,
    ConciliacionView,
    CorteView,
    CuentaDeBancoView,
    DepositoViewSet,
    EntradasYSalidasView,
    FichaViewSet,
    HistorialView,
    TercerosView,
)
from .views_adeudos import AdeudoViewSet, CuentaViewSet

router = SimpleRouter()
router.register("cuentas", CuentaViewSet, basename="cuenta")
router.register("adeudos", AdeudoViewSet, basename="adeudo")
router.register("conceptos", ConceptoViewSet, basename="concepto")
router.register("fichas", FichaViewSet, basename="ficha")
router.register("depositos", DepositoViewSet, basename="deposito")
urlpatterns = [
    path(
        "cuenta-de-banco/",
        CuentaDeBancoView.as_view(),
        name="pagos-cuenta-de-banco",
    ),
    path("alumnos/<str:matricula>/", AlumnoView.as_view(), name="pagos-alumno"),
    path(
        "alumnos/<str:matricula>/pagos/",
        HistorialView.as_view(),
        name="pagos-historial",
    ),
    path("terceros/", TercerosView.as_view(), name="pagos-terceros"),
    path(
        "terceros/<int:tercero>/pagos/", HistorialView.as_view(), name="pagos-historial"
    ),
    path("conciliacion/", ConciliacionView.as_view(), name="pagos-conciliacion"),
    path(
        "entradas-y-salidas/",
        EntradasYSalidasView.as_view(),
        name="pagos-entradas-y-salidas",
    ),
    path("corte/", CorteView.as_view(), name="pagos-corte"),
    path("auditoria.zip", AuditoriaZipView.as_view(), name="pagos-auditoria"),
    path("avisos/<str:codigo>/", AvisoView.as_view(), name="pagos-aviso"),
    path("avisos/<str:codigo>/revision/", AvisoRevisionView.as_view()),
    path("avisos/<str:codigo>/ficha/", AvisoFichaView.as_view()),
    path("avisos/<str:codigo>/documento/", AvisoDocumentoView.as_view()),
    path("avisos/<str:codigo>/recibo/", AvisoReciboView.as_view()),
    *router.urls,
]
