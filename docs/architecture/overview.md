# High-level design (HLD)

This is the accepted design. The application is built to it (phases 1 to 7); where the
code differs, this page names the difference. [Stages](stages.md) shows how it grew.

## Shape

One FastAPI application serves the API and the built React app. One SQLite file holds all
data. One background worker indexes repositories. Three outside services are used: GitHub
to download public repositories, Voyage for embeddings and reranking, and Claude (through the subscription or the API)
for answers.

## System diagram

```mermaid
flowchart TB
  USER([Developer]) --> WEB
  subgraph APP["One Python application"]
    API[B. API]
    REPO[C. Repositories and jobs]
    ING[D. Sources and safe ingestion]
    IDX[E. Analysis and indexing]
    CONV[H. Conversations and answer trace]
    ANS[G. Answering and citation check]
    RET[F. Retrieval]
    PROV[J. Provider adapters]
    DB[(I. Storage: SQLite data, keywords, vectors)]
    OBS[J. Logs and health]
  end
  WEB[A. Web app] -->|REST and event stream| API
  API --> REPO
  API --> CONV
  API -->|explorer reads| DB
  REPO --> ING --> IDX
  CONV --> ANS --> RET
  IDX --> DB
  RET --> DB
  CONV --> DB
  REPO --> DB
  ING --> GH[GitHub]
  IDX --> PROV
  RET --> PROV
  ANS --> PROV
  PROV --> VOY[Voyage: embeddings and rerank]
  PROV --> LLM[Claude API]
  APP -.-> OBS
```

## Coverage: every box has a low-level design

| Box | Low-level design | Stage | Requirements |
| --- | --- | --- | --- |
| A | [Web app](lld/web-app.md) | 1 to 4 | FR-034 to FR-039, NFR-006, NFR-007 |
| B | [API](lld/api.md) | 1 to 4 | FR-045, FR-047 |
| C | [Repositories and jobs](lld/repositories-jobs.md) | 1, 3 | FR-001, FR-003 to FR-006, FR-042, FR-044 |
| D | [Sources and safe ingestion](lld/ingestion.md) | 1 | FR-002, FR-007 to FR-012 |
| E | [Analysis and indexing](lld/indexing.md) | 1, 4 | FR-013 to FR-021 |
| F | [Retrieval](lld/retrieval.md) | 2, 4 | FR-022 to FR-027, FR-050 |
| G | [Answering and citations](lld/answering.md) | 2 | FR-028 to FR-033 |
| H | [Conversations and answer trace](lld/conversations.md) | 2, 3 | FR-040, FR-041, FR-043, FR-048, FR-049, FR-051 |
| I | [Storage](lld/storage.md) | 1 to 4 | Key entities, NFR-003 |
| J | [Providers, logs and security](lld/cross-cutting.md) | 1, 2 | FR-046, NFR-004, NFR-005, NFR-008 |

## Backend packages

All under `backend/src/app/`.

| Box | Packages |
| --- | --- |
| B | `api/`, `system/`, `explorer/`, `main.py`, `factory.py` |
| C | `repositories/`, `jobs/` |
| D | `sources/`, `ingestion/` |
| E | `analysis/` |
| F | `retrieval/` |
| G | `answering/` |
| H | `conversations/` |
| I | `storage/` |
| J | `providers/`, `core/` |

## Dependency rules

- `api` calls services. Services call interfaces. Only `providers/` and `storage/` import
  vendor SDKs or SQL.
- `analysis` is pure: text in, Pydantic models out. No network, no database.
- Dependencies are wired once in `factory.py` (`create_app`) and passed in; tests pass
  fakes for the outside services. No import cycles.
- Domain models, API schemas and database rows are separate types where they differ.

## Interfaces that tests replace

| Interface | Methods | Real implementation |
| --- | --- | --- |
| `RepositoryHost` | `resolve(source)`, `download(source, to)` | GitHub (the ZIP path reads an upload) |
| `LanguageParser` | `parse(path, content) -> ParsedFile` | tree-sitter |
| `Embedder` | `embed_documents(texts)`, `embed_query(text)` | Voyage |
| `VectorIndex` | `add`, `search(version_id, vector, filters, k)`, `delete` | sqlite-vec |
| `KeywordIndex` | `add`, `search(version_id, query, filters, k)`, `delete` | FTS5 |
| `Reranker` | `rerank(query, documents) -> scores` | Voyage, pass-through |
| `AnswerModel` | `rewrite(system, history, question)`, `stream(request)` yielding text, citation marks and one end event | Claude subscription or API |
| `JobControl` | `notify`, `stop_repository` | The in-process job worker |

Every search method requires `version_id`. It is taken from the repository record on the
server, never from the question, so isolation cannot be talked around.

## Related pages

[Stages](stages.md), [diagram review](diagram-review.md),
[data model](../reference/data-model.md), [API](../reference/api.md),
[decisions](../decisions/index.md).
