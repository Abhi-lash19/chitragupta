# Chitragupta backend: the real FastAPI app (`chitragupta serve`) plus the one-off library tools.
# Build context: the repository root (see .dockerignore: no key files, databases, private/ or tmp/ ever enter).
# No credentials are used or stored at build time; runtime keys arrive as read-only Compose secrets.
ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:e697c81897302a4c4333bade000d98038fbb21eb064f8ee1fd42d02ebcd9d337

FROM ${PYTHON_IMAGE} AS deps
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
COPY requirements-docker.lock /tmp/requirements-docker.lock
COPY requirements-knowledge-runtime.lock /tmp/requirements-knowledge-runtime.lock
# Hash-locked wheels only: the same versions as requirements-phase3.lock, Linux wheels.
RUN python -m venv /opt/venv \
 && /opt/venv/bin/python -m pip install --require-hashes --no-deps --only-binary=:all: -r /tmp/requirements-docker.lock
RUN /opt/venv/bin/python -m pip install --target /opt/venv/d82-packages \
    --require-hashes --no-deps --only-binary=:all: -r /tmp/requirements-knowledge-runtime.lock

FROM ${PYTHON_IMAGE} AS model
COPY src/ /build/src/
COPY docker/fetch_model.py /build/fetch_model.py
# The pinned embedding model, verified against the SHA-256 values in src/chitragupta/organize/embedder.py.
RUN PYTHONPATH=/build/src PYTHONDONTWRITEBYTECODE=1 python /build/fetch_model.py /models

FROM ${PYTHON_IMAGE} AS runtime
LABEL org.opencontainers.image.title="chitragupta-backend" \
      org.opencontainers.image.description="Chitragupta FastAPI backend (private, self-hosted)" \
      org.opencontainers.image.source="https://github.com/Abhi-lash19/chitragupta"
RUN groupadd --system --gid 10001 chitragupta \
 && useradd --system --uid 10001 --gid 10001 --home-dir /nonexistent --no-create-home --shell /usr/sbin/nologin chitragupta \
 && install -d -o 10001 -g 10001 -m 0700 /data \
 && install -d -o 10001 -g 10001 -m 0700 /backups
COPY --from=deps /opt/venv /opt/venv
COPY --from=model /models /opt/chitragupta/models
COPY src/ /opt/chitragupta/src/
RUN /opt/venv/bin/python -m compileall -q /opt/chitragupta/src
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/opt/chitragupta/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_OFFLINE=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    ORT_DISABLE_TELEMETRY=1 \
    CHITRAGUPTA_MODELS_DIR=/opt/chitragupta/models \
    CHITRAGUPTA_DATABASE=/data/library.sqlite3 \
    CHITRAGUPTA_BACKUP_DIR=/backups
USER 10001:10001
WORKDIR /data
ENTRYPOINT ["python", "-m", "chitragupta.container"]
CMD ["serve"]
