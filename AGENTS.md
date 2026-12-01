# Agent instructions

The single rulebook for every coding agent in this repo (Claude Code, GitHub
Copilot, OpenAI Codex, Google Antigravity and others). Tool-specific files only
point here; add shared rules here, not there.

## Current state

- Phases 1 to 7 are built in `backend/` and `frontend/`: repositories are added,
  indexed, browsed, re-indexed and deleted, and questions are answered with checked
  citations in a chat. The brief is in [assignment.md](assignment.md). The owner chose
  option 2, a Codebase Intelligence Assistant.
- The constitution is at version 2.0.1, approved by the owner. The
  [specification](specs/001-codebase-intelligence-assistant/spec.md) has been
  approved.
- The owner accepted the
  [technical plan](specs/001-codebase-intelligence-assistant/plan.md) and the
  [decision records](docs/decisions/index.md) on 2026-12-01.
- [Tasks](specs/001-codebase-intelligence-assistant/tasks.md) T001-T159 are done;
  Phase 8 (quality) is mostly done: T163 (the owner's judging) and T164 (model comparison)
  are open. Phase 9 is next. The owner approved the analysis on 2026-12-01. They also approved
  the answering service change (spec FR-052, ADR 0009).

## Priorities

From the brief: a solid, simple, well-engineered solution beats a complex one.
Prefer the fewest moving parts that meet the spec. Record skipped edge cases and
deferred work in the README instead of silently ignoring or building them.

## Stack

| Area | Required by owner |
| --- | --- |
| Backend | Python 3.11+, FastAPI, Pydantic v2, pydantic-settings, uv |
| Frontend | React, TypeScript, Tailwind CSS, Vite |
| Tests | Unit tests with pytest, Vitest and React Testing Library. See [Testing](#testing) |
| Quality | Ruff, Pyright, ESLint, Prettier |
| Docs | MkDocs with Material for MkDocs, all tech docs in `docs/` |
| Process | Full SDLC with Spec Kit |

npm is the default package manager; the owner may change it.

Accepted in ADRs: Claude Opus 5.5 through the subscription with
`claude-lite-llm==0.3.4` (API key optional, ADR 0009), `voyage-code-4` and
`rerank-3`, SQLite with sqlite-vec and FTS5, no orchestration framework,
tree-sitter, an in-process job worker. Pin TypeScript to 5.9.

## Layout

```text
backend/    pyproject.toml, src/, tests/
frontend/   package.json, src/ (tests in frontend/tests/)
docs/       MkDocs source; decisions/ holds ADRs
specs/      Spec Kit feature folders (created by Spec Kit)
.specify/   Spec Kit templates, scripts, constitution
```

Source and tests stay in separate directories.

## Commands

All of these were run on 2026-12-01. If one changes, update this section in the same
change.

```bash
# Docs (repo root)
uvx --with mkdocs-material mkdocs serve
uvx --with mkdocs-material mkdocs build --strict

# Backend (in backend/)
uv sync
uv run fastapi dev src/app/main.py
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest
uv run pytest tests/api/test_system.py::test_health      # single test
uv run python -m evals.run retrieval   # or answers, injection; real services

# Frontend (in frontend/)
npm install
npm run dev
npm run lint
npm run typecheck                                # tsc --noEmit
npm test -- --run
npm test -- --run tests/app/Layout.test.tsx -t "skip link"  # single test
npm run build
npm run gen:api            # after a backend schema change; commit the result

# Containers (repo root)
docker compose up --build                        # http://localhost:8000
docker compose -f compose.dev.yaml up --build    # http://localhost:5173

# Dependency scan
cd backend && uv export --no-dev --no-emit-project -o /tmp/req.txt && \
  uv run pip-audit -r /tmp/req.txt --require-hashes --disable-pip
cd frontend && npm audit
```

Set `APP_PORT` or `WEB_PORT` if the container ports are taken. Where `docker compose`
is not available, use `docker-compose`.

## SDLC with Spec Kit

Every feature goes through these steps in order. Commands are written as
`/speckit-<name>` (Claude Code skills); Codex uses `$speckit-<name>`; other
agents use whatever their Spec Kit integration installed.

| Step | Command | Output | Owner approval before moving on |
| --- | --- | --- | --- |
| Principles (once) | `constitution` | `.specify/memory/constitution.md` | Yes |
| Requirements | `specify` | `spec.md` | |
| Resolve gaps | `clarify` | updated `spec.md` | Yes |
| Design | `plan` | `plan.md` and design artifacts | Yes |
| Quality checklist | `checklist` | checklist for the feature | |
| Breakdown | `tasks` | `tasks.md` | |
| Consistency check | `analyze` | report; fix findings first | Yes |
| Build | `implement` | code and tests | |
| Gap check | `converge` | remaining tasks; loop to `implement` | |
| Verify and release | (no command) | definition of done below | Yes |

- [.specify/extensions.yml](.specify/extensions.yml) runs `speckit-docs-update`
  after `implement` and `converge`. It updates the README summary, status and
  notes, and the docs. An agent that does not run Spec Kit hooks runs that skill
  by hand when functionality is completed.
- Seed the constitution from this file so the two never disagree.
- The agent relays Spec Kit questions to the owner and never answers for them.
- A requirement change goes back to `spec.md` first, then plan, tasks and code.

## Engineering rules

The [constitution](.specify/memory/constitution.md) holds the full principles and
wins if this file disagrees. Rules for databases, authentication, pagination,
transactions, retries, tracing and similar apply only once the app has the thing
they govern. Record any that are skipped in the README.

Backend

- Pydantic models define every request, response, config and LLM structured
  output. No untyped dicts across module boundaries.
- Pyright runs in `strict` mode. No `# type: ignore` or `Any` without a comment
  saying why.
- Route handlers stay thin; logic lives in services. LLM, embedding and vector
  store clients sit behind interfaces so tests can fake them.
- Settings come from environment variables. Keep `.env.example` current.

Frontend

- TypeScript `strict`; no `any`. Function components and hooks.
- Tailwind utilities for styling. Handle loading, empty and error states.
- API types mirror the backend schema; generate them from OpenAPI where possible.
- The brief grades UI/UX, so check layouts in a real browser, not only in tests.

## Testing

- Write the failing test first for new behaviour and bug fixes.
- Unit tests make no network calls and no real LLM calls.
- Cover the main paths, error paths, edge cases and guardrails. Answer quality
  (retrieval and generation) is evaluated separately from unit tests.
- Never weaken an existing test to get a passing build.
- Integration and end-to-end tests are deferred. Say so in the README.

## Definition of done

1. Lint, format check, Pyright, TypeScript check and all tests pass, with output
   shown. Never report an unrun check as passing.
2. The feature was exercised in the running app.
3. Docs, `.env.example` and the commands above reflect the change.
4. `mkdocs build --strict` passes.
5. The README notes are updated.
6. Acceptance criteria are met and the work is reviewed against the spec.
7. Security implications are addressed and no critical or high-severity issue is
   introduced.

The finished submission is also expected to run in containers and to log enough
to trace a question through retrieval to the answer.

## Documentation

- Technical docs live in `docs/` and are listed in `mkdocs.yml`.
- Keep API documentation current. Each user story has implementation and testing
  notes in `docs/features/`.
- Each significant technical decision gets an ADR in `docs/decisions/`
  (`NNNN-title.md`: context, decision drivers, options considered, chosen
  approach, tradeoffs, consequences, reconsideration criteria).
- [README.md](README.md) holds setup, ways of working and notes, and links into
  `docs/`. Items a-i under "What to Submit" in `assignment.md` must all be
  covered there or in `docs/`.
- When a way of working changes, update README and this file together.

## Notes and the owner's voice

- After each piece of work, add a dated entry under the matching heading in the
  README "Notes" section.
- Write notes in plain human language: short sentences, first person where the
  owner said it, concrete detail. No marketing words, filler, emoji or
  boilerplate bullet lists. Rewrite anything that reads as machine output.
- Record only what happened or what the owner said. Never invent opinions,
  reasons or experiences.
- The brief asks for the candidate's own thinking. Sections marked
  "Owner to write" are left for the owner; an agent may list facts or ask
  questions, but does not write the answer.

## Git

Ask before committing or pushing. Never commit secrets or uploaded documents that
contain personal data.
