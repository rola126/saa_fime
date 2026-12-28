"""Rutas raíz del proyecto."""

from django.contrib import admin
from django.urls import include, path, re_path

from badges.views import DidDocumentView
from constancias import spa
from horarios.views_asistencia import ChecadorDeRedView

urlpatterns = [
    path("salud/", spa.salud),
    path("admin/", admin.site.urls),
    path(".well-known/did.json", DidDocumentView.as_view(), name="badges-did-json"),
    path("api/", include("constancias.urls")),
    # El checador físico: su protocolo ya trae estas direcciones.
    re_path(
        r"^iclock/(?P<pedido>cdata|getrequest|devicecmd|ping)(?:\.aspx)?$",
        ChecadorDeRedView.as_view(),
        name="checador-de-red",
    ),
    # Al final: cualquier otra ruta es de la app de React (p. ej. /emitir al recargar).
    # Sin ``FRONTEND_DIST`` (desarrollo) responde 404, como cualquier ruta inexistente.
    re_path(r"^(?!api/|admin/|static/|iclock/|\.well-known/)(?P<ruta>.*)$", spa.spa),
]
