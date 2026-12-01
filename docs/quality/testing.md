# Testing

| Level | Tool | Status |
| --- | --- | --- |
| Backend unit | pytest | Build with each feature, test first |
| Frontend unit | Vitest, React Testing Library | Build with each feature, test first |
| Retrieval and answer evaluation | Script using real providers | Build in the MVP ([evaluation](evaluation.md)) |
| Backend integration | pytest | Designed here, **deferred** |
| End to end | Playwright | Designed here, **deferred** |

The constitution (version 2.0.1) defers integration and end-to-end tests. Building them
needs an amendment first.

## Backend unit tests (`backend/tests/`)

No network and no real model. Fakes: `FakeEmbedder` (token hashing), `FakeReranker`,
`FakeAnswerModel` (scripted text and citations, failures and refusals), `FakeSource`.
Storage tests use a real SQLite file in a temporary folder, which is local and fast.

| Area | Must cover |
| --- | --- |
| Archive safety | Traversal, absolute paths, links, bombs, encrypted, corrupt, each limit; nothing left behind |
| GitHub source | URL rules, private, not found, rate limit, oversize (HTTP faked) |
| Filtering and redaction | Every skip reason; secrets removed, line count unchanged, absent from logs |
| Parsers | Symbols and lines per language, TSX, broken files |
| Endpoints, dependencies, imports | Fixture files per framework and manifest, unresolved cases |
| Chunking | Line ranges match source, oversize split, no empty pieces |
| Storage | Version swap, failed re-index keeps old data, deletion leaves no rows |
| Retrieval | Exact definitions kept, fusion order, filters, isolation between two repositories |
| Context | Token budgets, merging, history |
| Citations | Block to line mapping, invalid index and range, unsupported blocks, each outcome |
| Question service | Weak evidence skips the model, stop, retry, provider failures, limited search |
| Jobs | Stop on delete, restart recovery, shutdown, temporary file cleanup, one job per repository |
| Ingestion runner | Stage order, progress, failure and cleanup at every stage |
| Evaluation scoring | Each metric on known inputs |
| Answer trace and tips | Trace matches the search, cost arithmetic, missing price, each tip rule, rename limits |
| API | Status codes, error bodies, pagination, event order, host and origin checks |

## Frontend unit tests (`frontend/tests/`)

Network faked at the `fetch` boundary. Cover the event stream reader (split chunks,
errors), the add form and its errors, progress states, unverified to verified answers,
unsupported marking, tips, the answer trace panel, renaming, citation selection and highlighting, stale citations, safe rendering
of script and images, explorer filters, empty and error states, keyboard use.

## Integration tests (deferred, `backend/tests/integration/`)

The real application with fake providers: ZIP upload to ready; question to saved cited
answer; re-index success and failure; delete; two repositories stay isolated; restart.

## End-to-end tests (deferred, `frontend/e2e/`)

Playwright against the containers with fake providers: add a fixture ZIP, ask, follow a
citation; re-index and delete.

## Implementation and testing notes

Each user story has a page in [features](../features/index.md) recording what was built,
how it was tested, what was skipped and known problems.

## Fixtures

Small repositories written for this project: a FastAPI service, a Flask app, an Express
app in TypeScript, a mixed repository with skip cases and planted fake secrets, and
generated malicious archives. No third-party code or real personal data.

## Checks before done

Ruff, Pyright, pytest, ESLint, Prettier, TypeScript, Vitest, production build, a
dependency scan (`pip-audit` on the exported lock file and `npm audit`), strict MkDocs
build, and use of the running app.
