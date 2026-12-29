# API and background jobs. Build: docker compose -f docker-compose.prod.yml build
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# pg_dump / pg_restore for scripts/backup.py
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY alembic.ini pyproject.toml ./
COPY alembic ./alembic
COPY spa ./spa
COPY scripts ./scripts
# The clinic's public website (service "website"): served by the same image.
COPY websites/shared ./websites/shared
COPY websites/danama ./websites/danama
COPY websites/danama-v2 ./websites/danama-v2
COPY websites/apec-v2 ./websites/apec-v2
COPY websites/apec-app ./websites/apec-app

# Never run as root: a bug in the app must not own the container.
RUN useradd --create-home --uid 10001 spa && mkdir -p /app/storage /backups && chown -R spa /app/storage /backups
USER spa

EXPOSE 8000
# --proxy-headers: the visitor's address comes from Caddy's X-Forwarded-For (sign-in lockout, web chat limits).
# Only Caddy can reach this port (internal network), so trusting its headers is safe.
CMD ["sh", "-c", "python -m alembic upgrade head && exec uvicorn spa.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*' --no-server-header"]
