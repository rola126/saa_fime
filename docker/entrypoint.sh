#!/bin/sh
# Prepara la base de datos y arranca el servidor.
set -e
cd /app/backend

if [ -z "$DJANGO_SECRET_KEY" ] && [ "$DJANGO_DEBUG" != "1" ]; then
    echo "ERROR: falta DJANGO_SECRET_KEY. Copia .env.example a .env y defínela (ver README)." >&2
    exit 1
fi

# En Railway el disco del contenedor se borra en cada despliegue: sin Postgres se perdería todo.
if [ -n "$RAILWAY_ENVIRONMENT" ] && [ -z "$DATABASE_URL" ]; then
    echo "ERROR: falta DATABASE_URL. En Railway agrega el servicio Postgres y define en este servicio" >&2
    echo "       DATABASE_URL = \${{Postgres.DATABASE_URL}}  (ver docs/despliegue-railway.md). Sin base" >&2
    echo "       de datos externa, los documentos se borrarían en cada despliegue." >&2
    exit 1
fi

# Si la versión nueva cambia la base, antes se saca una copia aparte.
python manage.py migrate --check >/dev/null 2>&1 \
    || python manage.py respaldar --carpeta /respaldos/antes-de-actualizar || true

python manage.py migrate --noinput

# Carreras y plantillas iniciales. ACTUALIZAR_PLANTILLAS=1 restaura su texto (pierde ediciones).
if [ "$ACTUALIZAR_PLANTILLAS" = "1" ]; then
    python manage.py cargar_inicial --actualizar
else
    python manage.py cargar_inicial
fi

# Cada hora, para no depender del cron del servidor: la cuota de cada alumno, al empezar el ciclo; las
# clases que tocaban ayer, para la asistencia; y el respaldo de hoy, si todavía no está.
while :; do
    python manage.py cobrar_ciclo || true
    python manage.py tomar_asistencia || true
    ls /respaldos/db-"$(date +%Y%m%d)"-*.dump >/dev/null 2>&1 || python manage.py respaldar --carpeta /respaldos || true
    sleep 3600
done &

exec "$@"
