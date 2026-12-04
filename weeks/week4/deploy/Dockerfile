FROM python:3.11-slim

# Ephemeral filesystem: do not rely on container-local durable state.
# Checkpoints live in Postgres (or a mounted volume for SQLite fallback).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CHECKPOINTER_BACKEND=postgres \
    APP_HOST=0.0.0.0 \
    APP_PORT=8080

WORKDIR /app

# Week 1 fixtures/tools are imported at runtime via tools_bridge.
COPY weeks/week1/raw-loop/python /opt/week1-raw-loop/python
COPY weeks/week4/deploy/requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

COPY weeks/week4/deploy/app /app/app

# Non-root + resource-friendly defaults (Compose also sets mem/cpu limits).
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /app /data
USER appuser

EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
