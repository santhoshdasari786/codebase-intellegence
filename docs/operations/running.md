# Running locally

Repositories can be added by GitHub link or ZIP, are fetched, filtered, analysed and
indexed for search, asked about through the API, and deleted. Indexing needs
`VOYAGE_APIKEY` and sends redacted code to Voyage. Questions also send redacted evidence
and the question to Claude. The chat screen comes in the next phase.

## Requirements

Python 3.12 managed by uv (it must allow SQLite extensions), Node 24, Docker with
Compose, a Voyage model API key, and for answers either the Claude Code CLI with a Claude
subscription or an Anthropic API key.

Copy `.env.example` to `.env`. For the subscription, run `claude setup-token` and set
`CLAUDE_CODE_OAUTH_TOKEN`; this is optional on a machine where `claude` is signed in.

## Containers

```bash
docker compose up --build        # http://localhost:8000
```

One image built in two stages: Node builds the frontend and fetches the Claude Code CLI
(version 2.1.287); a Python slim image runs FastAPI, which serves the API and the built
files. One service runs with a named volume for `DATA_DIR`, keys from `.env`, a non-root
user, one server process, no Linux capabilities, and the port published on `127.0.0.1`
only. The subscription needs the token there.

For development, the second file runs the backend and the Vite server with the source
mounted and live reload. It polls for file changes, because change events do not cross
every virtual machine mount.

```bash
docker compose -f compose.dev.yaml up --build    # http://localhost:5173
```

If port 8000 or 5173 is taken, set `APP_PORT` or `WEB_PORT`. Where the Compose plugin is
not set up for `docker`, the standalone `docker-compose` command takes the same arguments.

Back up by copying the data volume while the service is stopped.

## Without containers

Commands are listed in `AGENTS.md` at the repository root. The backend listens on port
8000 and the Vite server on 5173, which passes `/api` to the backend. For other ports:

```bash
cd backend && uv run fastapi dev src/app/main.py --port 8100
cd frontend && API_PROXY_TARGET=http://127.0.0.1:8100 npm run dev -- --port 5174
```

The database is created in `backend/data/`, which git ignores.

## Health

`/api/v1/health` says the process is up. `/api/v1/ready` names a broken database or
search extension, or a missing setting. `/api/v1/system` lists the limits and missing
settings. `/openapi.json` describes the API.
