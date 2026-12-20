"""Configuración de Django. Todo valor sensible se lee de variables de entorno."""

import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name: str, default: str = "") -> list[str]:
    """Lee una lista separada por comas desde el entorno."""
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("Define DJANGO_SECRET_KEY (o DJANGO_DEBUG=1 en desarrollo).")
    SECRET_KEY = "solo-para-desarrollo-local"  # noqa: S105  # nosec B105

# Modo TEMPORAL sin login (entra como administrador). Solo en desarrollo local.
AUTH_DISABLED = os.environ.get("AUTH_DISABLED", "0") == "1"
if AUTH_DISABLED and not DEBUG:
    raise RuntimeError("AUTH_DISABLED=1 solo se permite con DJANGO_DEBUG=1.")

# Redes desde las que aplica el modo sin login (por defecto, solo esta computadora).
# En Docker las conexiones llegan con la IP del puente de Docker, así que el
# contenedor de prueba amplía este valor y publica su puerto solo en 127.0.0.1.
AUTH_DISABLED_REDES = env_list("AUTH_DISABLED_REDES", "127.0.0.1/32,::1/128")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
# Orígenes (https://servidor) que pueden enviar formularios si hay un proxy con HTTPS.
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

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
]

MIDDLEWARE = [
    # La primera: también ve las respuestas que WhiteNoise da por su cuenta.
    "constancias.seguridad.CabecerasSeguridadMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Tras SecurityMiddleware se inserta WhiteNoise (ver STATIC_ROOT, más abajo).
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "constancias.sin_login.SinLoginMiddleware",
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

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("DJANGO_DB_PATH", BASE_DIR / "db.sqlite3"),
        "OPTIONS": {
            # Varias secretarias emitiendo a la vez: las escrituras se serializan
            # (así dos peticiones nunca calculan el mismo folio) y esperan su turno.
            "transaction_mode": "IMMEDIATE",
            "timeout": 20,
        },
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
if FRONTEND_DIST:
    WHITENOISE_ROOT = FRONTEND_DIST  # /, /assets/..., /favicon.svg
    WHITENOISE_INDEX_FILE = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- API REST ---------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "constancias.sin_login.SinLoginAdmin",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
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
        "login": "10/min",
        "login_usuario": "10/min",
        "correo": "30/hour",  # envíos de documentos por correo, por usuario
    },
    # Cuántos proxies hay delante. Con 0 (sin proxy) la IP del cliente es la de la
    # conexión y la cabecera X-Forwarded-For se ignora: si no, cualquiera esquivaría
    # los límites de intentos cambiándola en cada petición. Con un proxy inverso: 1.
    "NUM_PROXIES": int(os.environ.get("NUM_PROXIES", "0")),
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=8),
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
# Prefijo del folio: clave del área que expide (SACAD = Secretaría Académica).
FOLIO_PREFIJO = os.environ.get("FOLIO_PREFIJO", "SACAD")
LEMA = os.environ.get("LEMA", "En el bien fincamos el saber")  # vacío = sin lema
FIRMANTE_NOMBRE = os.environ.get("FIRMANTE_NOMBRE", "Dr. Jesús Rolando Rodríguez Silva")
FIRMANTE_CARGO = os.environ.get(
    "FIRMANTE_CARGO",
    "Director de la Facultad de Ingeniería Mecánica y Eléctrica, Unidad Norte",
)

# URL pública de verificación (la que lleva el QR): la página del frontend/FIME.
VERIFY_BASE_URL = os.environ.get("VERIFY_BASE_URL", "http://localhost:5173/verificar")

# Sincronización hacia la web de la FIME (vacío = desactivada).
FIME_SYNC_URL = os.environ.get("FIME_SYNC_URL", "")
FIME_SYNC_SECRET = os.environ.get("FIME_SYNC_SECRET", "")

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
