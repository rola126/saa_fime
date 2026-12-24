#!/bin/sh
# Respaldo de la base de datos (documentos, PDF, usuarios, padrón: todo está en Postgres).
# Se corre en el SERVIDOR, desde cualquier carpeta:   ./docker/respaldar.sh [carpeta] [días]
#   carpeta: dónde guardar los respaldos (por defecto ./respaldo)
#   días:    cuántos días se conservan los respaldos viejos en esa carpeta (por defecto 14)
# Programarlo cada noche (crontab -e):
#   0 2 * * * /ruta/al/proyecto/docker/respaldar.sh >> /var/log/respaldo-constancias.log 2>&1
# Ojo: un respaldo que solo vive en el mismo servidor no sirve si el servidor se pierde.
# Copia los archivos a otro lugar con regularidad (ver docs/despliegue-vps.md).
set -eu
cd "$(dirname "$0")/.."

destino="${1:-./respaldo}"
dias="${2:-14}"
mkdir -p "$destino"
chmod 700 "$destino"
archivo="$destino/db-$(date +%Y%m%d-%H%M%S).dump"

# Copia coherente aunque el sistema esté en uso, y comprobación de que se puede leer.
docker compose exec -T db pg_dump -U constancias --format=custom constancias > "$archivo"
docker compose exec -T db pg_restore --list < "$archivo" > /dev/null
chmod 600 "$archivo"

find "$destino" -name 'db-*.dump' -mtime +"$dias" -delete
echo "$(date '+%F %T') respaldo listo: $archivo ($(du -h "$archivo" | cut -f1))"
