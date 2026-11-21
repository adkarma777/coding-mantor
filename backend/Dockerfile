# Production image for the FastAPI backend.
#   docker build -t coding-mentor-backend ./backend
# Migrations run as a separate one-shot command (see docker-compose.prod.yml),
# not on every container start — parallel replicas would race.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# Never bake local secrets/data into the image (also see .dockerignore).
RUN rm -f .env coding_mentor.db && rm -rf .pgdata tests venv

RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

# WEB_CONCURRENCY: worker processes. Each holds up to DB_POOL_SIZE+DB_MAX_OVERFLOW
# Postgres connections — keep the total under max_connections.
# --proxy-headers: trust X-Forwarded-* from the load balancer in front.
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY:-2} --proxy-headers --forwarded-allow-ips=${FORWARDED_ALLOW_IPS:-127.0.0.1} --no-server-header"]
