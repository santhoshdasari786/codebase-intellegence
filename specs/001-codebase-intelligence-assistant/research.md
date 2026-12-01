# Research: Codebase Intelligence Assistant

Gathered 2026-11-30. Full comparisons are in the decision records.

## Major decisions

| Topic | Decision | Rationale | Alternatives considered |
| --- | --- | --- | --- |
| LLM | Claude Opus 5.5 ([0001](../../docs/decisions/0001-llm-provider-and-model.md)), by subscription or API ([0009](../../docs/decisions/0009-claude-subscription-access.md)) | Owner uses the subscription; citations are checked by code | Sonnet 5.5, Haiku 5.5, other providers, local |
| Embeddings | `voyage-code-4` ([0002](../../docs/decisions/0002-embedding-model.md)) | Code retrieval model, free allowance | Voyage lite, OpenAI, local open models |
| Storage | SQLite, sqlite-vec, FTS5 ([0003](../../docs/decisions/0003-vector-database.md)) | One transaction, nothing to run | LanceDB, Chroma, Qdrant, pgvector, managed |
| Orchestration | None ([0004](../../docs/decisions/0004-rag-orchestration.md)) | Linear pipeline | LlamaIndex, LangChain, Haystack |
| Parsing | tree-sitter ([0005](../../docs/decisions/0005-code-parsing-strategy.md)) | Three languages, error tolerant | ast, language servers, ctags |
| Jobs | In-process worker ([0006](../../docs/decisions/0006-background-jobs.md)) | No extra service | Huey, ARQ, Celery |
| Reranking | Fusion and `rerank-3` ([0007](../../docs/decisions/0007-retrieval-and-reranking.md)) | Score for declining | Fusion only, local cross-encoder |

## Smaller decisions

Recorded as [decision 0008](../../docs/decisions/0008-supporting-choices.md).

| Topic | Decision | Rationale | Alternatives |
| --- | --- | --- | --- |
| GitHub download | Commit archive over HTTPS | One safety path with ZIP; no git binary, hooks or submodules | `git clone` |
| Secret detection | Own pattern rules and file name list | Line-preserving redaction, few false positives | `detect-secrets` (latest release 2024), gitleaks binary |
| Database access | `sqlite3` and SQL migration files | Virtual tables suit plain SQL | SQLAlchemy and Alembic |
| Streaming | Server-sent events over POST | One direction, simple | WebSockets, polling |
| Job progress | Polling | Simplest | A second event stream |
| Containers | One image, one service | Fewest parts | Separate web server |
| Dependency scan | `pip-audit`, `npm audit` | Free, local | Hosted scanners |

## Verified

| Check | Result |
| --- | --- |
| sqlite-vec 0.1.9 with partition key, filters, rollback, delete | Works; timings in 0003 |
| Same in `python:3.12-slim`, arm64 | Works |
| System Python 3.11 on this machine | Cannot load SQLite extensions; use uv-managed Python |
| tree-sitter 0.27 with the chosen grammars | Works, including TSX and a broken file |
| TypeScript latest is 7.0.2 | `typescript-eslint` allows below 6.1, `openapi-typescript` 5.x: pin 5.9 |
| Claude citations | Custom content gives block ranges; citations stream; not usable with structured outputs |
| Voyage price and limits | `voyage-code-4` $0.12 and `rerank-3` $0.05 per million tokens, 200M free each; 2,000 requests a minute at the base tier |

Package versions seen on PyPI and npm: FastAPI 0.165.0, Pydantic 2.14.4,
pydantic-settings 2.16.3, anthropic 2.14.0, claude-lite-llm 0.3.4, voyageai 0.6.0, sqlite-vec 0.1.9,
tree-sitter 0.27.0, React 19.3.1, Vite 8.4.0, Tailwind CSS 4.3.5, Vitest 5.1.2.

## Not verified

- Retrieval and answer quality of any chosen model on our questions.
- Token overhead of line-level citation documents on the API route. First-text latency was
  measured for the subscription route only
  ([0009](../../docs/decisions/0009-claude-subscription-access.md)).
- Provider limits and the Voyage opt-out on a new account.
- Search timings used random vectors.
