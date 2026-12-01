# Implementation Plan: Codebase Intelligence Assistant

**Branch**: `001-codebase-intelligence-assistant` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-codebase-intelligence-assistant/spec.md`

**Status**: Accepted by the owner on 2026-12-01.

## Summary

A single FastAPI application with a React front end. A background worker ingests a public
GitHub repository or ZIP safely, parses it with tree-sitter and stores text, symbols,
keyword index and vectors in one SQLite file. Questions use hybrid retrieval and
reranking, then Claude answers with citations that the server checks before they become
selectable. The default is the owner's subscription; an API key can be chosen instead.

## Technical Context

**Language/Version**: Python 3.12 (3.11+ allowed by the owner); TypeScript 5.9 on Node 24.
3.12 is one fixed version, comes with uv-managed Python that can load the vector search
extension (tested), and meets the 3.11+ rule.

**Primary Dependencies**: FastAPI, Pydantic v2, pydantic-settings, claude-lite-llm 0.3.4, anthropic, voyageai,
tree-sitter and grammars, sqlite-vec, httpx, structlog, pathspec, packaging,
python-multipart; React 19, Vite 8, Tailwind CSS 4, react-router, TanStack Query and
Virtual, react-markdown, shiki, openapi-typescript. Versions are locked at scaffold time.

**Development and run tools**: uvicorn through `fastapi[standard]`, pytest-asyncio, PyYAML
(evaluation questions), pip-audit; jsdom, `@testing-library/jest-dom`,
`@testing-library/user-event`, typescript-eslint.

**Storage**: One SQLite database (relational, FTS5, sqlite-vec). See
[decision 0003](../../docs/decisions/0003-vector-database.md).

**Testing**: pytest, Vitest, React Testing Library; separate evaluation runner. See
[testing](../../docs/quality/testing.md).

**Target Platform**: Local machine and one Linux container; modern desktop browsers.

**Project Type**: Web application (backend and frontend).

**Performance Goals**: 500 files indexed within 5 minutes; first answer text within 5 s and
completion within 20 s at the 90th percentile; explorers within 2 s.

**Constraints**: Mandatory owner stack; one process; no extra services to run; repository
code never executed.

**Scale/Scope**: One user, at least 10 repositories of up to 2,000 files, 6 screens.

No item remains marked NEEDS CLARIFICATION. Open risks are listed below.

## Constitution Check

Checked before research and again after design. Result: **pass, with the exceptions in
Complexity Tracking**.

| Principle | How the design meets it |
| --- | --- |
| I Simplicity | One process, one database, no framework, no queue service |
| II Architecture | Interfaces around providers and storage; pure analysis package |
| III Coding standards | Strict Pyright and TypeScript; Pydantic at every boundary |
| IV Frontend | All states designed; accessibility and real-browser checks |
| V Backend | Thin routes, central errors, cursor pagination, atomic version swap |
| VI Database (now applies) | Normalized tables, SQL migrations, indexes, transactions, separate API schemas |
| VII Security | [Security design](../../docs/operations/security.md); exceptions below |
| VIII Testing | Unit tests first with fakes; evaluation separate |
| IX Observability | Structured logs with one trace id; health and readiness |
| X Documentation | Pages in `docs/`; eight accepted records |

## Project Structure

### Documentation (this feature)

```text
specs/001-codebase-intelligence-assistant/
├── spec.md
├── plan.md
├── research.md
├── data-model.md        # points to docs/reference/data-model.md
├── contracts/
│   └── rest-api.md      # points to docs/reference/api.md
├── quickstart.md
└── tasks.md             # created by /speckit-tasks
```

Technical content lives once, in `docs/`, as the owner requires.

### Source Code (repository root)

```text
backend/
├── pyproject.toml
├── src/app/
│   ├── main.py
│   ├── api/  core/  jobs/  storage/ (migrations/)
│   ├── system/  repositories/  sources/  ingestion/
│   ├── analysis/ (parsers/, endpoints/, dependencies/, chunking.py)
│   ├── providers/  retrieval/  answering/  conversations/
├── tests/ (fixtures/)
└── evals/
frontend/
├── package.json
├── src/ (app/, api/, features/, components/)
└── tests/
Dockerfile
compose.yaml
compose.dev.yaml
```

**Structure Decision**: Web application layout from `AGENTS.md`. The empty `src/` and
`tests/` folders at the repository root are not used; the owner decides whether to remove
them.

## Design

| Topic | Page |
| --- | --- |
| High-level design | [HLD](../../docs/architecture/overview.md) |
| Staged diagrams | [Stages](../../docs/architecture/stages.md) |
| Check of the planning sketches | [Review](../../docs/architecture/diagram-review.md) |
| Ingestion, parsing, chunking | [Ingestion](../../docs/architecture/ingestion.md) |
| Retrieval, context, citations, guardrails | [Retrieval and answers](../../docs/architecture/retrieval-and-answers.md) |
| Screens and libraries | [Frontend](../../docs/architecture/frontend.md) |
| Data | [Data model](../../docs/reference/data-model.md) |
| REST and events | [API](../../docs/reference/api.md) |
| Decisions | [Records](../../docs/decisions/index.md) |

## HLD and LLD coverage

Every box in the high-level design has a low-level design with its own diagrams.

| HLD box | LLD | Stage | Phases |
| --- | --- | --- | --- |
| A Web app | [web-app](../../docs/architecture/lld/web-app.md) | 1-4 | 1-3, 7 |
| B API | [api](../../docs/architecture/lld/api.md) | 1-4 | 1-3, 5, 6 |
| C Repositories and jobs | [repositories-jobs](../../docs/architecture/lld/repositories-jobs.md) | 1, 3 | 2, 3, 5 |
| D Sources and safe ingestion | [ingestion](../../docs/architecture/lld/ingestion.md) | 1 | 2, 3 |
| E Analysis and indexing | [indexing](../../docs/architecture/lld/indexing.md) | 1, 4 | 4, 5 |
| F Retrieval | [retrieval](../../docs/architecture/lld/retrieval.md) | 2, 4 | 6 |
| G Answering and citations | [answering](../../docs/architecture/lld/answering.md) | 2 | 6 |
| H Conversations and trace | [conversations](../../docs/architecture/lld/conversations.md) | 2, 3 | 6, 7 |
| I Storage | [storage](../../docs/architecture/lld/storage.md) | 1-4 | 1-6 |
| J Providers, logs, security | [cross-cutting](../../docs/architecture/lld/cross-cutting.md) | 1, 2 | 1, 5, 6, 8 |

Diagrams change with the code: the change that alters a flow updates its LLD, and a
finished stage is marked on the stages page.

## Implementation Phases

The owner set these nine phases when tasks were generated on 2026-12-01. Task detail is in
[tasks.md](tasks.md). Each phase ends with passing checks and updated docs and notes.

| Phase | Scope | Done when |
| --- | --- | --- |
| 1 Foundation | Both applications, tooling, settings, errors, database, containers, risk measurements | All commands run |
| 2 Repository management | Submit, list, delete, add screen | AC-01, AC-02 |
| 3 Ingestion | Fetch, safe extraction, filtering, redaction, jobs, progress | AC-03 to AC-05 |
| 4 Code intelligence | Parsing, symbols, imports, endpoints, dependencies | AC-06, AC-07 |
| 5 Indexing | Chunks, embeddings, publish, re-index, read APIs | AC-08; AC-17 and AC-23 backend only, completed in phase 7 |
| 6 Retrieval and answers | Search, context, generation, citation check, history, trace | AC-09 to AC-14, AC-19 to AC-22, first evaluation runs |
| 7 Frontend | Dashboard, explorers, chat, citations, conversations | AC-15, AC-16; completes AC-17 and AC-23 |
| 8 Quality | Test review, evaluation, security, builds | Success criteria reported |
| 9 Documentation and delivery | Docs, README, screenshots | Brief items a to i covered |

Stages 1 to 5 group these by what a user can do. Stage 1 is phases 1 to 5 plus the add and
progress screens; stage 2 adds phase 6 and the chat tasks of phase 7; stage 3 and stage 4
are the rest of phases 5 and 7; stage 5 is phases 8 and 9. The smallest useful release is
stage 2.

## Risks

| Risk | Response |
| --- | --- |
| Line-level citation blocks cost too many tokens | Phase 1 measurement; group several lines per block |
| First text slower than 5 s or answers slower than 20 s | Low effort, show stages, compare Sonnet 5.5 |
| Subscription limits, wrapper behaviour or missed markers | Measure early (T027); `api` choice remains |
| New-account rate limits slow indexing | Batch, back off, show progress; check limits in phase 1 |
| Unsupported-statement rule misfires | Unit cases and evaluation; adjust the rule through the spec |
| sqlite-vec is pre-1.0 | Pinned, behind an interface |
| Answer trace and cost add work to phase 6 | Collected in one place; panel stays simple |
| Scope is large for an assignment | Priority order and the spec's cut order |

## Complexity Tracking

| Exception | Why needed | Simpler or stricter alternative rejected because |
| --- | --- | --- |
| No authentication or authorization (VII) | Spec: single local user | Sign-in adds work with no user to separate; mitigated by local-only binding and origin checks |
| Stored code not encrypted at rest by the app (VII) | Relies on disk encryption | Database encryption adds key handling and a custom SQLite build. **Accepted by the owner on 2026-12-01**; recorded in spec NFR-004 and the README |
| No metrics or tracing (IX, SHOULD) | Logs cover tracing a question | Extra services |
| Integration and end-to-end tests deferred (VIII) | Constitution 2.0.1 | They are designed now; building them needs an amendment |
| Three external providers' interfaces plus storage interfaces (I) | Required for tests and replacement (II) | Direct SDK calls cannot be faked cleanly |
