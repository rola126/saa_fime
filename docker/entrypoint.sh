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

python manage.py migrate --noinput

# Carreras y plantillas iniciales. ACTUALIZAR_PLANTILLAS=1 restaura su texto (pierde ediciones).
if [ "$ACTUALIZAR_PLANTILLAS" = "1" ]; then
    python manage.py cargar_inicial --actualizar
else
    python manage.py cargar_inicial
fi

# Al empezar el ciclo, la cuota de cada alumno. Cada hora, para no depender del cron del servidor.
while :; do
    python manage.py cobrar_ciclo || true
    sleep 3600
done &

exec "$@"
