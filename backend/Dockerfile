# syntax=docker/dockerfile:1
# One Python project, three images: api (no video libs), worker (+ video libs), dev (+ test tools).
ARG PYTHON_VERSION=3.14
FROM python:${PYTHON_VERSION}-slim AS base
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir uv==0.13.15
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./

FROM base AS api-venv
RUN uv sync --locked --no-dev

FROM base AS worker-venv
RUN uv sync --locked --no-dev --extra worker

FROM base AS dev-venv
RUN uv sync --locked --extra worker

FROM python:${PYTHON_VERSION}-slim AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"
RUN useradd --system --uid 10001 --create-home arty
WORKDIR /app

FROM runtime AS api
COPY --from=api-venv /opt/venv /opt/venv
COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations
USER arty
EXPOSE 8000
# The request middleware logs method, status, duration and request ID; uvicorn's own access log
# would print the raw request target (query string), so it is off here and in configure_logging.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM runtime AS worker
COPY --from=worker-venv /opt/venv /opt/venv
COPY app ./app
USER arty
CMD ["celery", "-A", "app.workers.celery_app:celery_app", "worker", "--loglevel=INFO"]

# Test image: run as root so tools can write caches; never deployed.
FROM runtime AS dev
# pyright (PyPI) runs on a Node runtime it downloads; Node needs libatomic1, which slim lacks.
# Warm the download at build time so quality gates do not depend on the network at run time.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=dev-venv /opt/venv /opt/venv
RUN pyright --version
COPY . .
CMD ["pytest"]
