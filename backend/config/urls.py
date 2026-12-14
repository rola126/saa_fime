"""Rutas raíz del proyecto."""

from django.contrib import admin
from django.urls import include, path, re_path

from constancias import spa

urlpatterns = [
    path("salud/", spa.salud),
    path("admin/", admin.site.urls),
    path("api/", include("constancias.urls")),
    # Al final: cualquier otra ruta es de la app de React (p. ej. /emitir al recargar).
    # Sin ``FRONTEND_DIST`` (desarrollo) responde 404, como cualquier ruta inexistente.
    re_path(r"^(?!api/|admin/|static/)(?P<ruta>.*)$", spa.spa),
]
