# ==============================================================================
# Stage 1: Compilar SPA React + Vite
# ==============================================================================
FROM node:20-alpine AS frontend-builder

WORKDIR /app/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build

# ==============================================================================
# Stage 2: Runtime Python + FastAPI (sirve API, WebSockets y frontend/dist)
# ==============================================================================
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SQLITE_PATH=/app/data/students.db

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./
COPY plantilla_carga_resultados.xlsx ./
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN adduser --disabled-password --gecos "" appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app/data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/info', timeout=3)" || exit 1

# Un solo worker por diseño: salas de juego en vivo (WebSockets) y rate limiter en memoria.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
