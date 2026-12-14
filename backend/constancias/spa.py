"""Entrega del frontend compilado y chequeo de salud (para el contenedor)."""

from pathlib import Path

from django.conf import settings
from django.db import connection
from django.http import FileResponse, Http404, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


@require_GET
@never_cache
def spa(request, ruta=""):
    """Devuelve ``index.html``; las rutas internas (``/emitir``…) las resuelve React."""
    if not settings.FRONTEND_DIST:
        raise Http404
    index = Path(settings.FRONTEND_DIST) / "index.html"
    if not index.is_file():
        raise Http404
    return FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")


@require_GET
@never_cache
def salud(request):
    """Responde 200 si la aplicación y la base de datos funcionan (sin login)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"ok": True})
