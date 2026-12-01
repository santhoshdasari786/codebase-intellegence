# syntax=docker/dockerfile:1

# Stage 1: build the web app and fetch the Claude Code CLI.
FROM node:24-bookworm-slim AS web-deps
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci --no-audit --no-fund

FROM web-deps AS web
ARG CLAUDE_CODE_VERSION=2.1.287
# Only this package may run its install script, which puts the native program in place.
RUN npm install --global --prefix /opt/claude --no-audit --no-fund \
      --allow-scripts=@anthropic-ai/claude-code \
      "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}"
COPY frontend/ ./
RUN npm run build

# Stage 2: the application.
FROM python:3.12-slim-bookworm AS runtime
COPY --from=ghcr.io/astral-sh/uv:0.10.2 /uv /usr/local/bin/uv
ENV UV_PYTHON_PREFERENCE=only-system \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache
COPY backend/src ./src
RUN uv sync --locked --no-dev --no-cache
COPY --from=web /web/dist ./static
COPY --from=web /opt/claude/lib/node_modules/@anthropic-ai/claude-code/bin/claude.exe /usr/local/bin/claude
RUN useradd --uid 10001 --create-home app && install -d -o app -g app /data
ENV PATH="/app/.venv/bin:${PATH}" \
    DATA_DIR=/data \
    STATIC_DIR=/app/static \
    CLAUDE_BIN=/usr/local/bin/claude \
    DISABLE_AUTOUPDATER=1
USER app
RUN claude --version
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')"]
# One process: the job worker lives inside it. It listens on all container interfaces;
# compose publishes the port on the local machine only.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", \
     "--no-server-header", "--timeout-graceful-shutdown", "10"]
