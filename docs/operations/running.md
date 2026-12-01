# Running locally

The application does not exist yet. This describes the target.

## Requirements

Python 3.12 managed by uv (it must allow SQLite extensions), Node 24, Docker, a Voyage
model API key, and for answers either the Claude Code CLI with a Claude subscription or an
Anthropic API key.

Copy `.env.example` to `.env`. For the subscription, run `claude setup-token` and set
`CLAUDE_CODE_OAUTH_TOKEN`; this is optional on a machine where `claude` is signed in.

## Development

Backend on port 8000 and the Vite server on 5173 with `/api` proxied to the backend.
Commands are listed in `AGENTS.md` at the repository root.

## Containers

One image built in two stages: Node builds the frontend; a Python slim image runs FastAPI,
which serves the API and the built files. `docker compose up` starts one service, with a
named volume for `DATA_DIR`, keys from `.env`, and the port published on `127.0.0.1:8000`.
It runs as a non-root user with one server process. The image includes the Claude Code CLI
at a pinned version; the subscription needs the token there.

For development, `compose.dev.yaml` runs the backend and the Vite server with the source
mounted and live reload, using the same ports bound to `127.0.0.1`.

Back up by copying the data volume while the service is stopped.
