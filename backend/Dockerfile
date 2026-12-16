# syntax=docker/dockerfile:1
# One Python project, three images: api (no video libs), worker (+ video libs), dev (+ test tools).
# The owner pinned CPython 3.14.11 (backend/.python-version agrees; a unit test checks that).
ARG PYTHON_VERSION=3.14.11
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
ARG PYTHON_VERSION
# Lets `python -m app.tools.check_python_version` verify the interpreter inside any image.
ENV ARTY_PYTHON_VERSION=${PYTHON_VERSION} \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"
ARG ARTY_UID=10001
RUN useradd --system --uid ${ARTY_UID} --create-home arty
# Inherited by later stages, so the worker can declare the uid it must run as.
ENV ARTY_UID=${ARTY_UID}
WORKDIR /app

FROM runtime AS api
LABEL io.arty.image-target="api"
COPY --from=api-venv /opt/venv /opt/venv
COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations
USER arty
EXPOSE 8000
# The request middleware logs method, status, duration and request ID; uvicorn's own access log
# would print the raw request target (query string), so it is off here and in configure_logging.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

# MediaPipe's native libmediapipe.so links against libEGL.so.1 and libGLESv2.so.2. Python imports
# succeed without them and the first mp.Image fails, so the worker and dev images install them.
# The API image does not (no video libraries there). Only these two packages, no recommends, no
# desktop or GPU runtime; python -m app.tools.check_video_libs proves the library really loads.
FROM runtime AS runtime-video
RUN apt-get update \
    && apt-get install -y --no-install-recommends libegl1 libgles2 \
    && rm -rf /var/lib/apt/lists/*

FROM runtime-video AS worker
LABEL io.arty.image-target="worker"
COPY --from=worker-venv /opt/venv /opt/venv
COPY app ./app
USER arty
# The video gate (app.tools.check_video_libs) fails if the worker does not run as this user.
ENV ARTY_EXPECTED_UID=${ARTY_UID}
CMD ["celery", "-A", "app.workers.celery_app:celery_app", "worker", "--loglevel=INFO"]

# Test image: run as root so tools can write caches; never deployed.
FROM runtime-video AS dev
LABEL io.arty.image-target="dev"
# pyright (PyPI) runs on a Node runtime it downloads; Node needs libatomic1, which slim lacks.
# Warm the download at build time so quality gates do not depend on the network at run time.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=dev-venv /opt/venv /opt/venv
RUN pyright --version
COPY . .
CMD ["pytest"]
