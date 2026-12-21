#!/bin/sh
# Respaldo de la base de datos (documentos, PDF, usuarios, padrón: todo está en ese archivo).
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
archivo="$destino/db-$(date +%Y%m%d-%H%M%S).sqlite3"

# Copia coherente aunque el sistema esté en uso (no basta con copiar el archivo a mano) y
# comprobación de que la copia no está dañada; si lo estuviera, el script se detiene.
docker compose exec -T web python -c "import sqlite3,sys; o=sqlite3.connect('/data/db.sqlite3'); d=sqlite3.connect('/data/respaldo.sqlite3'); o.backup(d); r=d.execute('PRAGMA integrity_check').fetchone()[0]; d.close(); sys.exit(0 if r=='ok' else 'respaldo dañado: '+r)"
docker compose cp web:/data/respaldo.sqlite3 "$archivo"
docker compose exec -T web rm /data/respaldo.sqlite3
chmod 600 "$archivo"

find "$destino" -name 'db-*.sqlite3' -mtime +"$dias" -delete
echo "$(date '+%F %T') respaldo listo: $archivo ($(du -h "$archivo" | cut -f1))"
