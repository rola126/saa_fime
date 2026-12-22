# Sistema de constancias FIME: una sola imagen (API Django + frontend React).
# Construir:  docker compose up -d --build   (ver README, «Instalación en el servidor»)

ARG NODE_IMAGE=node:22-slim
ARG PYTHON_IMAGE=python:3.13-slim

# --- 1) Compila el frontend -------------------------------------------------
FROM ${NODE_IMAGE} AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- 2) Aplicación -----------------------------------------------------------
FROM ${PYTHON_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=America/Monterrey

WORKDIR /app/backend
# postgresql-client trae pg_dump, que usa «manage.py respaldar» cuando la base es Postgres.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=frontend /app/dist /app/frontend-dist
COPY docker/entrypoint.sh /entrypoint.sh

# Usuario sin privilegios; /data guarda la base de datos (volumen).
RUN useradd --uid 10001 --home-dir /app --no-create-home app \
    && sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh \
    && mkdir -p /data && chown app:app /data \
    && DJANGO_DEBUG=1 python manage.py collectstatic --noinput

# La dirección del QR (VERIFY_BASE_URL) no se fija aquí: sale de DOMINIO o la define cada despliegue.
ENV FRONTEND_DIST=/app/frontend-dist \
    DJANGO_DB_PATH=/data/db.sqlite3

USER app
# Sin la instrucción VOLUME (Railway no la admite): el volumen lo declaran los docker-compose.
EXPOSE 8000

# PORT lo define Railway; sin él, 8000.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os, urllib.request as u; u.urlopen('http://127.0.0.1:%s/salud/' % os.environ.get('PORT', '8000'), timeout=4)"

ENTRYPOINT ["/entrypoint.sh"]
# Escucha en $PORT (Railway lo asigna); sin él, en el 8000. «exec» deja a gunicorn como proceso principal.
CMD ["sh", "-c", "exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 4 --access-logfile - --no-control-socket"]
