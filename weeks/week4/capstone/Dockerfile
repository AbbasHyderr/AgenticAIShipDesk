# --- UI build ---
FROM node:22-alpine AS ui
WORKDIR /ui
COPY weeks/week4/capstone/web/package.json weeks/week4/capstone/web/package-lock.json* ./
RUN npm install
COPY weeks/week4/capstone/web/ ./
RUN npm run build

# --- API + static UI ---
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CHECKPOINTER_BACKEND=postgres \
    APP_HOST=0.0.0.0 \
    APP_PORT=8080 \
    WEEK4_OFFLINE=1 \
    OTEL_CONSOLE=0

WORKDIR /app

# Week 1 fixtures/tools imported at runtime.
COPY weeks/week1/raw-loop/python /opt/week1-raw-loop/python
COPY weeks/week4/capstone/requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

COPY weeks/week4/capstone /app
COPY --from=ui /ui/dist /app/web/dist

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /app /data
USER appuser

ENV WEEK1_PYTHON_PATH=/opt/week1-raw-loop/python \
    SQLITE_PATH=/data/checkpoints.db \
    OTEL_CONSOLE=0

EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
