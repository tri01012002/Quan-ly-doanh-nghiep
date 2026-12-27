# The demo in one image: the API, the built web app and the launcher. Production uses the Dockerfile at the root.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PYTHONPATH=/app:/demo
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY alembic.ini pyproject.toml ./
COPY alembic ./alembic
COPY spa ./spa
COPY scripts ./scripts
COPY web/dist ./web/dist
COPY websites/danama ./websites/danama
COPY websites/danama-v2 ./websites/danama-v2
COPY websites/shared ./websites/shared
COPY deploy/demo/start.py deploy/demo/demo_app.py /demo/
RUN useradd --create-home --uid 10001 spa && mkdir -p /app/storage && chown spa /app/storage
USER spa
EXPOSE 8000 8001 8002
CMD ["python", "/demo/start.py"]
