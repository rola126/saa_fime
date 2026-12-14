"""Cabeceras de seguridad para todo lo que entrega el servidor.

``XFrameOptionsMiddleware`` de Django no ve lo que WhiteNoise contesta por su cuenta
(el frontend compilado y sus archivos), así que este middleware va en primer lugar de
la lista: toda respuesta, venga de donde venga, pasa por él al salir.

* ``X-Frame-Options: DENY`` y ``frame-ancestors 'none'``: ninguna otra página puede
  incrustar el sistema en un marco (clickjacking).
* ``Content-Security-Policy`` en las páginas HTML: el navegador solo ejecuta scripts
  que sirve este mismo servidor, de modo que un texto inyectado no puede correr código
  ni mandar datos a otro sitio. No se aplica al panel ``/admin/`` de Django, que trae
  algunos scripts dentro de la página.

Si en algún navegador la política estorbara (p. ej. al abrir un PDF), se apaga con
``DJANGO_CSP=0`` sin tocar las demás cabeceras.
"""

from django.conf import settings

POLITICA_CSP = "; ".join(
    (
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",  # React pone estilos en línea
        "img-src 'self' data: blob:",  # vista previa de la foto y QR
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'self' blob:",  # el visor de PDF abre el documento desde un blob:
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    )
)


class CabecerasSeguridadMiddleware:
    """Agrega las cabeceras de seguridad a cada respuesta."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """Completa las cabeceras sin pisar las que otra capa ya haya puesto."""
        respuesta = self.get_response(request)
        respuesta.headers.setdefault("X-Frame-Options", "DENY")
        es_html = respuesta.headers.get("Content-Type", "").startswith("text/html")
        if es_html and settings.CSP_ACTIVA and not request.path.startswith("/admin/"):
            respuesta.headers.setdefault("Content-Security-Policy", POLITICA_CSP)
        return respuesta
