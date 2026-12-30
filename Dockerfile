# syntax=docker/dockerfile:1

# Dependencies, embedding model and our own code reach the image in separate layers, so an ordinary
# merge only changes the last one, which is small. Keep each stage free of files it does not need:
# whatever it copies or mounts decides when its layer, and the download on the server, is renewed.

# Dependencies stage: the locked dependencies, without the project, into /app/.venv.
FROM python:3.14-slim AS dependencies

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --locked --no-dev --no-install-project


# Model stage: the embedding model (ADR-0016). It has its own huggingface-hub, not the one in
# uv.lock, so that updating a dependency does not download the model again.
FROM python:3.14-slim AS model

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
COPY src/claims_assistant/rag/download_model.py /download_model.py
RUN --mount=type=cache,target=/root/.cache/uv \
    uv run --no-project --with huggingface-hub==2.8.0 python /download_model.py /model \
    && rm -rf /model/.cache


# Runtime stage: the layers above, the files read at startup, our code and an unprivileged user.
FROM python:3.14-slim

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

# Owned by root, so the app user can read and run it but not change it. `--link` keeps each layer
# independent: new dependencies do not renew the model's layer, although it comes after theirs.
COPY --link --from=dependencies /app/.venv /app/.venv
# The default of EMBEDDING_MODEL_PATH.
COPY --link --from=model /model /app/.models/jina-embeddings-v2-base-es
# Read at startup (RULES_PATH and POLICY_WORDING_PATH). The sample claims stay out.
COPY rules /app/rules
COPY data/policy_wording /app/data/policy_wording
# The simulated policy API runs from this same image with another command (ADR-0012: one image).
COPY mock_services /app/mock_services
COPY data/policies /app/data/policies
# Run by the `migrate` service before the API starts.
COPY alembic.ini /app/alembic.ini
COPY migrations /app/migrations
# Our own code goes last and outside the virtual environment: it changes on almost every merge.
COPY src /app/src

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
USER app

EXPOSE 8000

# The slim image has no curl, so the probe uses the standard library.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

CMD ["uvicorn", "--factory", "claims_assistant.api.app:create_app", "--host", "0.0.0.0", "--port", "8000"]
