# LLD I: storage

Tables and rules are in the [data model](../../reference/data-model.md). Choice:
[decision 0003](../../decisions/0003-vector-database.md).

## Access

```mermaid
flowchart LR
  S[Services] --> REP[Repository interfaces]
  S --> VI[VectorIndex]
  S --> KI[KeywordIndex]
  REP --> CONN[Connection factory: WAL, foreign keys, sqlite-vec]
  VI --> CONN
  KI --> CONN
  CONN --> DB[(one SQLite file)]
  MIG[Numbered SQL migrations at startup] --> DB
```

## Version publishing

```mermaid
flowchart LR
  A[staging rows, invisible to search] -->|one transaction| B[current]
  B --> C[old version rows, vectors and keywords removed]
  A -->|failure| D[staging removed, current unchanged]
```

Rules: calls run in a thread pool; writes are short batches; searches always filter by
version; virtual table rows are deleted explicitly.

## Tables by stage

| Stage | Tables |
| --- | --- |
| 1 | `repository`, `repository_version`, `ingestion_job`, `file`, `symbol`, `chunk`, `chunk_vector`, `chunk_fts` |
| 2 | `conversation`, `message`, `citation`, `answer_trace` |
| 3 | No new tables |
| 4 | `endpoint`, `dependency`, `import_edge` |
