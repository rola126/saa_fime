"""Rutas del Tablero de la dirección (``/api/tablero/``)."""

from django.urls import path

from . import views

urlpatterns = [
    path("resumen/", views.ResumenTableroView.as_view(), name="tablero-resumen"),
    path("informe.pdf", views.InformeTableroPdfView.as_view(), name="tablero-informe"),
]
