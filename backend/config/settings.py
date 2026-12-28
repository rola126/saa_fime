"""Configuración de Django. Todo valor sensible se lee de variables de entorno."""

import os
import tempfile
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name: str, default: str = "") -> list[str]:
    """Lee una lista separada por comas desde el entorno."""
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


def sin_repetidos(valores: list[str]) -> list[str]:
    """Quita los valores repetidos conservando el orden."""
    return list(dict.fromkeys(valores))


def base_de_datos_desde_url(url: str) -> dict:
    """Convierte ``postgresql://usuario:clave@host:5432/base`` en config de Django."""
    partes = urlparse(url)
    if partes.scheme not in ("postgres", "postgresql"):
        raise RuntimeError("DATABASE_URL debe empezar con postgresql://")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(partes.path.lstrip("/")),
        "USER": unquote(partes.username or ""),
        "PASSWORD": unquote(partes.password or ""),
        "HOST": partes.hostname or "",
        "PORT": str(partes.port or ""),
        # Conexión persistente (revisando que siga viva), no una por petición.
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        # Lo que venga después del «?» (p. ej. sslmode=require) pasa tal cual al driver.
        "OPTIONS": dict(parse_qsl(partes.query)),
    }


DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("Define DJANGO_SECRET_KEY (o DJANGO_DEBUG=1 en desarrollo).")
    SECRET_KEY = "solo-para-desarrollo-local"  # noqa: S105  # nosec B105

# Railway define esta variable en todo servicio de su plataforma. Ahí el sistema
# siempre está detrás de su proxy (HTTPS, IP real en X-Real-IP).
EN_RAILWAY = bool(os.environ.get("RAILWAY_ENVIRONMENT"))

# Cuántos proxies hay delante (0 = ninguno). Con 0 la IP del cliente es la de la
# conexión y la cabecera X-Forwarded-For se ignora: si no, cualquiera esquivaría los
# límites de intentos cambiándola en cada petición. Con el proxy de Docker (Caddy) o
# Railway: 1.
NUM_PROXIES = int(os.environ.get("NUM_PROXIES", "1" if EN_RAILWAY else "0"))
if NUM_PROXIES:
    # Tras el proxy la conexión llega por HTTP: su cabecera dice si la visita fue HTTPS.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Cabecera donde el proxy deja la IP del visitante, si no es X-Forwarded-For (Railway:
# X-Real-IP). Sin ella, todos los visitantes compartirían los límites de intentos,
# porque parecerían una sola IP.
CLIENT_IP_HEADER = os.environ.get("CLIENT_IP_HEADER", "X-Real-IP" if EN_RAILWAY else "")

# Nombres públicos del sistema: el dominio propio (DOMINIO) y el que asigna Railway.
# Se permiten solos como host y como origen de formularios, y de ellos sale la
# dirección del QR.
DOMINIO = os.environ.get("DOMINIO", "").strip().lower()
DOMINIOS_PUBLICOS = [
    d
    for d in (DOMINIO, os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip().lower())
    if d
]

# Otra dirección para alumnos y externos (opcional): ahí no existe la entrada del
# personal. Vacía, o repetida, todo va en una sola.
DOMINIO_ALUMNOS = os.environ.get("DOMINIO_ALUMNOS", "").strip().lower()
if DOMINIO_ALUMNOS in DOMINIOS_PUBLICOS:
    DOMINIO_ALUMNOS = ""
DIRECCION_ALUMNOS = f"https://{DOMINIO_ALUMNOS}" if DOMINIO_ALUMNOS else ""
_DOMINIOS = DOMINIOS_PUBLICOS + ([DOMINIO_ALUMNOS] if DOMINIO_ALUMNOS else [])

ALLOWED_HOSTS = sin_repetidos(
    env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
    + _DOMINIOS
    # Las comprobaciones de salud de Railway llegan con este nombre de host.
    + (["healthcheck.railway.app"] if EN_RAILWAY else [])
)
# Orígenes (https://servidor) que pueden enviar formularios si hay un proxy con HTTPS.
CSRF_TRUSTED_ORIGINS = sin_repetidos(
    env_list("CSRF_TRUSTED_ORIGINS") + [f"https://{d}" for d in _DOMINIOS]
)

# Carpeta con el frontend compilado (``npm run build``). Si se define, Django lo sirve
# junto con la API (una sola aplicación, un solo puerto): así corre en Docker.
FRONTEND_DIST = os.environ.get("FRONTEND_DIST", "")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "constancias",
    "mantenimiento",
    "pagos",
    "solicitudes",
    "compras",
    "horarios",
    "privacidad",
    "laboratorios",
    "comunicacion",
    "capacitacion",
    "atencion",
    "tablero",
    "extracurriculares",
    "oficios",
    "reservas",
    "evidencias",
    "contabilidad",
    "badges",
    "cursos",
    "acceso",
]

MIDDLEWARE = [
    # Primero: deja la IP real del visitante donde la leen los límites de intentos.
    "constancias.seguridad.IpRealMiddleware",
    # Cabeceras de seguridad: también ve las respuestas que WhiteNoise da por su cuenta.
    "constancias.seguridad.CabecerasSeguridadMiddleware",
    "constancias.seguridad.SinNulosMiddleware",
    # Antes de WhiteNoise, que entrega la portada del personal por su cuenta.
    "constancias.seguridad.DominioAlumnosMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Tras SecurityMiddleware se inserta WhiteNoise (ver STATIC_ROOT, más abajo).
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "constancias.seguridad.LimiteAccesoAdminMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "acceso.bitacora.BitacoraMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Plantillas del proyecto (identidad del panel /admin/). Van antes que las de
        # las apps, así que sobrescriben las de django.contrib.admin.
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Solo Postgres. En el servidor, DATABASE_URL es obligatoria (Railway la da). En
# desarrollo, sin ella, se usa el servicio «db» de docker-compose.local.yml.
DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    if not DEBUG:
        raise RuntimeError(
            "Define DATABASE_URL (postgresql://usuario:clave@host/base)."
        )
    DATABASE_URL = "postgresql://constancias:solo-local@127.0.0.1:55434/constancias"
DATABASES = {"default": base_de_datos_desde_url(DATABASE_URL)}

# Dónde se guardan los contadores de los límites de intentos. En producción gunicorn
# corre varios procesos: con la memoria de cada uno (la caché por defecto) cada proceso
# contaría aparte y el límite real sería varias veces el declarado. Una caché en
# archivos la comparten todos los procesos del contenedor (se vacía al redesplegar, sin
# consecuencias).
if not DEBUG:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
            "LOCATION": os.environ.get(
                "CACHE_DIR", str(Path(tempfile.gettempdir()) / "constancias-cache")
            ),
        }
    }

_PV = "django.contrib.auth.password_validation"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"{_PV}.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Monterrey"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# WhiteNoise sirve los estáticos de Django (panel /admin/) y, si hay, el frontend.
if FRONTEND_DIST or STATIC_ROOT.exists():
    MIDDLEWARE.insert(
        MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,
        "whitenoise.middleware.WhiteNoiseMiddleware",
    )
WHITENOISE_ALLOW_ALL_ORIGINS = False  # otras páginas no los necesitan
if FRONTEND_DIST:
    WHITENOISE_ROOT = FRONTEND_DIST  # /, /assets/..., /favicon.svg
    WHITENOISE_INDEX_FILE = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- API REST ---------------------------------------------------------------
# Las fotos van dentro de lo que se manda, y varias pasan de los 2.5 MB que Django deja.
# Es el mismo tope que tiene el servidor web (docker/Caddyfile).
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "acceso.modulos.SesionPorModulo",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "300/min",
        # Por IP: en la facultad todos salen a internet con la misma, y entrar son
        # dos peticiones (contraseña y código).
        "login": "20/min",
        "login_usuario": "10/min",
        "checador": "240/min",
        "correo": "30/hour",  # envíos de documentos por correo, por usuario
        # La página de los alumnos. Entrar no pide un segundo paso: por matrícula se
        # permiten menos intentos que al personal.
        "portal": "300/min",
        "portal_entrar": "120/min",  # un salón completo crea su contraseña a la vez
        "portal_matricula": "30/hour",
        "portal_codigo": "5/hour",  # correos a un mismo alumno
        "cursos_entrar": "20/min",
        "cursos_registro": "10/min",
        "cursos_recuperar": "10/hour",
        "cursos_mensaje": "30/hour",
    },
    "NUM_PROXIES": NUM_PROXIES,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # Un archivo, solo donde se sube: ahí la vista pide MultiPartParser.
    "DEFAULT_PARSER_CLASSES": ["constancias.seguridad.ObjetoJSONParser"],
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=8),
    # Cambiar la contraseña cierra las sesiones abiertas con la anterior.
    "CHECK_REVOKE_TOKEN": True,
}

# Origen(es) del frontend autorizados a llamar la API.
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")

# Ninguna página puede incrustar el sistema en un marco (clickjacking).
X_FRAME_OPTIONS = "DENY"

# Política de contenido (CSP) en las páginas del sistema; DJANGO_CSP=0 la apaga.
CSP_ACTIVA = os.environ.get("DJANGO_CSP", "1") == "1"

# La sesión del panel /admin/ dura una jornada (como el token de la API), no 2 semanas.
SESSION_COOKIE_AGE = 8 * 60 * 60

# --- Seguridad en producción -------------------------------------------------
if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    # HSTS (el navegador exige HTTPS en adelante): 0 = apagado. Actívalo solo cuando
    # el servidor ya responda bien por HTTPS, p. ej. DJANGO_HSTS_SECONDS=31536000.
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "0"))
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = (
        os.environ.get("DJANGO_HTTPS", "1") == "1"
    )

# --- Sistema de constancias --------------------------------------------------
INSTITUCION = os.environ.get("INSTITUCION", "Universidad Autónoma de Coahuila")
DEPENDENCIA = os.environ.get(
    "DEPENDENCIA", "Facultad de Ingeniería Mecánica y Eléctrica"
)
# La FIME tiene dos unidades; esta distingue a la Unidad Norte de la Unidad Laguna.
UNIDAD = os.environ.get("UNIDAD", "Unidad Norte")
CIUDAD = os.environ.get("CIUDAD", "Monclova, Coahuila")
PIE_DIRECCION = os.environ.get(
    "PIE_DIRECCION",
    "Barranquilla S/N, Col. Guadalupe, C.P. 25750 Monclova, Coah. México.|"
    "Tel. 866 635 3847, www.uadec.mx/fime-un/",
)
LOGO_PATH = os.environ.get("LOGO_PATH", str(BASE_DIR / "assets" / "logo_uadec.png"))
LOGO_FACULTAD_PATH = os.environ.get(
    "LOGO_FACULTAD_PATH", str(BASE_DIR / "assets" / "logo_fime.png")
)
LEMA = os.environ.get("LEMA", "En el bien fincamos el saber")  # vacío = sin lema
FIRMANTE_NOMBRE = os.environ.get("FIRMANTE_NOMBRE", "Dr. Jesús Rolando Rodríguez Silva")
FIRMANTE_CARGO = os.environ.get(
    "FIRMANTE_CARGO",
    "Director de la Facultad de Ingeniería Mecánica y Eléctrica, Unidad Norte",
)

# URL pública de verificación (la que lleva el QR): la página del frontend/FIME.
# Si no se define, se arma con el dominio público (DOMINIO o, si falta, el de Railway).
VERIFY_BASE_URL = os.environ.get("VERIFY_BASE_URL") or (
    f"https://{DOMINIOS_PUBLICOS[0]}/verificar"
    if DOMINIOS_PUBLICOS
    else "http://localhost:5173/verificar"
)

# Cuenta donde pagan los alumnos, mientras nadie la ponga en Pagos, «Cuenta de banco».
# Nunca en el código.
CUENTA = {
    "beneficiario": os.environ.get("CUENTA_BENEFICIARIO", ""),
    "numero": os.environ.get("CUENTA_NUMERO", ""),
    "clabe": os.environ.get("CUENTA_CLABE", ""),
}

# Sincronización hacia la web de la FIME (vacío = desactivada).
FIME_SYNC_URL = os.environ.get("FIME_SYNC_URL", "")
FIME_SYNC_SECRET = os.environ.get("FIME_SYNC_SECRET", "")

# Clave secreta opcional para sellar los documentos emitidos con HMAC-SHA256.
SELLO_CLAVE = os.environ.get("SELLO_CLAVE", "")

# Insignias digitales (Open Badges 3.0). La llave privada Ed25519 va en .env (PEM o
# base64 de 32 bytes). En desarrollo, si falta, se deriva de SECRET_KEY.
BADGES_LLAVE_PRIVADA = os.environ.get("BADGES_LLAVE_PRIVADA", "")
BADGES_EMISOR_NOMBRE = os.environ.get(
    "BADGES_EMISOR_NOMBRE", f"{DEPENDENCIA} — {INSTITUCION}"
)
BADGES_EMISOR_CORREO = os.environ.get("BADGES_EMISOR_CORREO", "")
BADGES_BASE_URL = os.environ.get("BADGES_BASE_URL") or (
    f"https://{DOMINIOS_PUBLICOS[0]}" if DOMINIOS_PUBLICOS else "http://localhost:5173"
)

# Envío del documento por correo (opcional). Sin EMAIL_HOST el envío queda apagado y
# la pantalla no lo ofrece. Los datos del servidor de correo van en .env, no en el
# código.
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_SSL = os.environ.get("EMAIL_USE_SSL", "0") == "1"  # puerto 465
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "1") == "1" and not EMAIL_USE_SSL
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = (
    os.environ.get("EMAIL_FROM", "") or EMAIL_HOST_USER or "constancias@localhost"
)
CORREO_ACTIVO = bool(EMAIL_HOST)
# Dominio al que se puede enviar un documento. Es obligatorio: si la variable viene
# vacía se usa el institucional; no hay forma de apagar la restricción por .env.
CORREO_DOMINIO = (
    (os.environ.get("CORREO_DOMINIO", "") or "uadec.edu.mx").strip().lower().lstrip("@")
)
