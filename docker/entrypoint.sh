#!/bin/sh
# Prepara la base de datos y las llaves y arranca el servidor.
set -e
cd /app/backend

if [ -z "$DJANGO_SECRET_KEY" ] && [ "$DJANGO_DEBUG" != "1" ]; then
    echo "ERROR: falta DJANGO_SECRET_KEY. Copia .env.example a .env y defínela (ver README)." >&2
    exit 1
fi

python manage.py migrate --noinput

# Llaves de sello: se crean solo la primera vez y viven en el volumen (¡respáldalas!).
if [ ! -f "$KEYS_DIR/private.pem" ]; then
    python manage.py generar_llaves
fi

# Carreras y plantillas iniciales. ACTUALIZAR_PLANTILLAS=1 restaura su texto (pierde ediciones).
if [ "$ACTUALIZAR_PLANTILLAS" = "1" ]; then
    python manage.py cargar_inicial --actualizar
else
    python manage.py cargar_inicial
fi

exec "$@"
