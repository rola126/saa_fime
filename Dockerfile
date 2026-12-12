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
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=frontend /app/dist /app/frontend-dist
COPY docker/entrypoint.sh /entrypoint.sh

# Usuario sin privilegios; /data guarda la base de datos y las llaves (volumen).
RUN useradd --uid 10001 --home-dir /app --no-create-home app \
    && sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh \
    && mkdir -p /data && chown app:app /data \
    && DJANGO_DEBUG=1 python manage.py collectstatic --noinput

ENV FRONTEND_DIST=/app/frontend-dist \
    DJANGO_DB_PATH=/data/db.sqlite3 \
    KEYS_DIR=/data/keys \
    VERIFY_BASE_URL=http://localhost:8000/verificar

USER app
VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/salud/', timeout=4)"

ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", \
     "--workers", "2", "--threads", "4", "--access-logfile", "-"]
