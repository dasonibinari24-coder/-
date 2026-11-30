FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/app/data \
    APP_DATA_DIR=/app/data \
    XDG_CACHE_HOME=/app/data/.cache \
    HF_HOME=/app/data/.cache/huggingface

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . ./
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

USER appuser

CMD ["sh", "-c", "gunicorn --workers 1 --threads 4 --timeout 1200 --bind 0.0.0.0:${PORT:-10000} app:app"]
