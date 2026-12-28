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
* ``IpRealMiddleware``: detrás de un proxy que deja la IP del visitante en otra cabecera
  (Railway: ``X-Real-IP``), la pone donde leen los límites de intentos.
* ``SinNulosMiddleware``: una dirección con el carácter nulo se rechaza con 400.
* ``ObjetoJSONParser``: a la API solo se le mandan objetos JSON con texto que se pueda
  guardar; los archivos, solo donde se suben.
* ``DominioAlumnosMiddleware``: separa la dirección de alumnos y externos de la del
  personal.
* ``LimiteAccesoAdminMiddleware``: frena la fuerza bruta contra el formulario de
  ``/admin/login/``, que (a diferencia del login de la API) no tiene límite propio.

Si en algún navegador la política estorbara (p. ej. al abrir un PDF), se apaga con
``DJANGO_CSP=0`` sin tocar las demás cabeceras.
"""

import ipaddress
import re

from django.conf import settings
from django.core.cache import cache
from django.http import (
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseNotFound,
    HttpResponseRedirect,
)
from django.http.request import split_domain_port
from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser
from rest_framework.throttling import BaseThrottle

POLITICA_CSP = "; ".join(
    (
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",  # React pone estilos en línea
        "img-src 'self' data: blob:",  # vista previa de la foto y QR
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'self' blob:",  # el visor de PDF abre el documento desde un blob:
        "frame-src blob:",  # la hoja que se revisa antes de generar
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    )
)


def contar(clave: str, ventana: int) -> int:
    """Suma un intento a ``clave`` y devuelve cuántos van en estos segundos."""
    cache.add(clave, 0, ventana)
    try:
        return cache.incr(clave)
    except ValueError:  # la clave venció entre el add y el incr
        cache.set(clave, 1, ventana)
        return 1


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


class SinNulosMiddleware:
    """Postgres no admite el carácter nulo: buscarlo daría un error 500.

    Lo que se manda en JSON lo revisa ``ObjetoJSONParser``.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """Nadie escribe un nulo en una dirección: es un error o un ataque."""
        if "%00" in request.META.get("QUERY_STRING", "") or "\0" in request.path_info:
            return HttpResponseBadRequest("Dirección no válida.")
        return self.get_response(request)


NIVELES_MAXIMO = 10  # una dentro de otra; lo que manda el sistema no pasa de 4


def _revisar(dato, nivel: int = 0) -> None:
    """``ValueError`` si trae un nulo, medio emoji o demasiadas listas anidadas."""
    if nivel > NIVELES_MAXIMO:
        raise ValueError
    if isinstance(dato, str):
        if "\0" in dato:
            raise ValueError
        dato.encode()
    elif isinstance(dato, dict):
        _revisar([*dato, *dato.values()], nivel)
    elif isinstance(dato, list):
        for uno in dato:
            _revisar(uno, nivel + 1)


class ObjetoJSONParser(JSONParser):
    """Rechaza con 400 lo que daría un error 500, a veces con el cambio ya hecho."""

    def parse(self, stream, media_type=None, parser_context=None) -> dict:
        """El objeto que se mandó."""
        try:
            datos = super().parse(stream, media_type, parser_context)
            _revisar(datos)
        except (ValueError, RecursionError) as error:
            raise ParseError from error
        if not isinstance(datos, dict):
            raise ParseError
        return datos


class DominioAlumnosMiddleware:
    """En la dirección de alumnos y externos no existe el sistema del personal.

    Solo actúa con ``DOMINIO_ALUMNOS``. En la del personal, las páginas de ellos mandan
    a la suya: así sirven los enlaces y los QR que ya se entregaron. La verificación de
    documentos se abre en las dos.
    """

    SUYAS = re.compile(r"/(alumnos|servicios|avisar|privacidad)(/|$)")
    TAMBIEN = re.compile(
        r"/(verificar|insignia|cursos|constancia-curso)(/|$)"
        r"|/\.well-known/did\.json$"
        r"|/api/(portal|pagos/avisos|verificar"
        r"|privacidad/(aviso|mis-datos)|atencion/mis-casos"
        r"|extracurriculares/portal|badges/publico|cursos/(publico|aula))/"
        r"|/assets/"
        r"|/(favicon\.png|icons\.svg|manifest\.webmanifest)$"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """Lo que no está en la lista, en esa dirección no existe."""
        if not settings.DOMINIO_ALUMNOS:
            return self.get_response(request)
        ruta = request.path_info
        suya = self.SUYAS.match(ruta)
        if split_domain_port(request.get_host())[0] != settings.DOMINIO_ALUMNOS:
            if suya:
                direccion = settings.DIRECCION_ALUMNOS + request.get_full_path()
                return HttpResponseRedirect(direccion)
        elif ruta == "/":
            return HttpResponseRedirect("/alumnos")
        elif not suya and not self.TAMBIEN.match(ruta):
            return HttpResponseNotFound(
                "Esta página no existe.", content_type="text/plain; charset=utf-8"
            )
        return self.get_response(request)


class LimiteAccesoAdminMiddleware:
    """Limita los intentos de contraseña del formulario de ``/admin/login/``.

    Con el sistema en internet cualquiera puede probar contraseñas ahí. Se cuentan los
    envíos del formulario por IP y por nombre de usuario (como el login de la API):
    pasado el tope, responde 429 el resto del minuto. Ver el formulario no cuenta.
    """

    RUTA = "/admin/login/"
    INTENTOS = 10  # por minuto, por IP y por usuario
    VENTANA = 60  # segundos

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """Corta el envío del formulario si ya se pasó del límite."""
        if request.method == "POST" and request.path == self.RUTA:
            usuario = str(request.POST.get("username", "")).strip().lower()[:150]
            claves = [f"admin-login-ip:{BaseThrottle().get_ident(request)}"]
            if usuario:
                claves.append(f"admin-login-usuario:{usuario}")
            # Se cuentan todas (sin cortar en la primera): ambos contadores avanzan.
            excedido = [contar(c, self.VENTANA) > self.INTENTOS for c in claves]
            if any(excedido):
                return HttpResponse(
                    "Demasiados intentos. Espera un minuto e inténtalo de nuevo.",
                    status=429,
                    content_type="text/plain; charset=utf-8",
                )
        return self.get_response(request)


class IpRealMiddleware:
    """Toma la IP del visitante de ``CLIENT_IP_HEADER`` (en Railway, ``X-Real-IP``).

    Sin esto, detrás de ese proxy todos los visitantes parecerían tener la misma IP y
    los límites de intentos (contraseñas, consultas públicas) se agotarían entre todos
    a la vez. Solo actúa si ``CLIENT_IP_HEADER`` está definida: nunca se confía en una
    cabecera que el proxy no garantiza. Si falta o no es una IP válida, la petición
    queda como llegó.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """Deja la IP real en ``REMOTE_ADDR`` y en ``X-Forwarded-For`` (DRF)."""
        cabecera = settings.CLIENT_IP_HEADER
        if cabecera:
            # Se lee de META y no de request.headers: DRF lee la IP de esa vista, que
            # Django arma una sola vez, así que no debe armarse antes de corregir META.
            clave = "HTTP_" + cabecera.upper().replace("-", "_")
            valor = str(request.META.get(clave, "")).split(",")[0].strip()
            try:
                ip = str(ipaddress.ip_address(valor))
            except ValueError:
                ip = ""
            if ip:
                request.META["REMOTE_ADDR"] = ip
                request.META["HTTP_X_FORWARDED_FOR"] = ip
                request.__dict__.pop("headers", None)  # que se rearme con lo corregido
        return self.get_response(request)
