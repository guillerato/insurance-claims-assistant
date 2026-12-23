# syntax=docker/dockerfile:1

# Build stage: resolve the locked dependencies, then install the project, into /app/.venv.
FROM python:3.14-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

# Dependencies only, in their own layer: it is rebuilt only when pyproject.toml or uv.lock change.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --locked --no-dev --no-install-project

# The project itself, installed as a regular package so the runtime stage needs no sources.
# Only named paths are copied: nothing else from the build context reaches the image.
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable


# Runtime stage: the virtual environment, the files read at startup and an unprivileged user.
FROM python:3.14-slim

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

# Owned by root, so the app user can read and run it but not change it.
COPY --from=builder /app/.venv /app/.venv
# Read at startup (RULES_PATH and POLICY_WORDING_PATH). The sample claims stay out.
COPY rules /app/rules
COPY data/policy_wording /app/data/policy_wording
# The simulated policy API runs from this same image with another command (ADR-0012: one image).
COPY mock_services /app/mock_services
COPY data/policies /app/data/policies

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app
USER app

EXPOSE 8000

# The slim image has no curl, so the probe uses the standard library.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

CMD ["uvicorn", "--factory", "claims_assistant.api.app:create_app", "--host", "0.0.0.0", "--port", "8000"]
