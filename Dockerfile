# Official python:3.12-slim is a multi-arch image (amd64 + arm64), so this
# builds natively on Windows, Intel/Apple Silicon macOS, and Linux.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY run.py .

# Run as an unprivileged user. The SQLite database lives in /app/instance,
# which docker-compose mounts as a named volume so data survives restarts.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/instance \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# One worker process keeps a single in-process SECRET_KEY fallback and avoids
# concurrent SQLite writers; threads handle concurrent requests.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "4", "--access-logfile", "-", "run:app"]
