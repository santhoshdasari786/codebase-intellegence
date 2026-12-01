# 0003: Vector database and storage

**Status**: Accepted by the owner on 2026-12-01. **Date**: 2026-11-30

## Context

One local user, at least 10 repositories of up to 2,000 files, searches filtered by
repository version, language, file kind, symbol kind and path. A re-index must replace the
old index only on success, and deletion must remove everything.

## Decision drivers

1. Version swap and deletion that cannot half-happen.
2. Metadata filtering.
3. Keyword search alongside vectors.
4. Nothing extra to run.
5. Speed at this size.

## Options considered

| Option | Runs as | Filtering | Keyword search | Consistency with app data | Notes |
| --- | --- | --- | --- | --- | --- |
| SQLite + sqlite-vec + FTS5 | In process, one file | Partition key and metadata columns | FTS5 trigram | One transaction covers everything | Pre-1.0, exact (brute force) search |
| LanceDB | In process, folder | SQL style filters | Built in | Second store to keep in step | Fast indexes; newer |
| Chroma | In process or server | Metadata filters | Built in | Second store | Heavier dependency tree |
| Qdrant | Server (or limited local mode) | Strong payload filters | Sparse vectors | Second store, extra container | Best path to scale |
| PostgreSQL + pgvector | Server | SQL | Full text | One transaction | Extra container and administration |
| Managed (for example Pinecone) | Service | Good | Varies | Second store | Sends code and vectors to another vendor |

## Chosen approach

One SQLite database holds relational data, an FTS5 trigram index and a `vec0` vector table
partitioned by repository version, using sqlite-vec 0.1.9. Cost is zero.

## Measured on 2026-11-30

Apple M4 Pro, random 1024-dimension vectors, 60,000 rows (40,000 in the searched
partition), sqlite-vec 0.1.9.

| Check | Result |
| --- | --- |
| Insert 60,000 vectors and keyword rows | 16.4 s |
| Nearest 40 in one partition | 48 ms median |
| Same with a language filter | 39 ms median |
| Nearest 10 limited to a set of row ids | 347 ms, single run |
| Trigram match | 1.7 ms |
| Delete a 20,000 row partition | 3.2 s |
| Rollback after delete | Rows kept |
| Database size | 255 MB for 60,000 rows |
| Load in `python:3.12-slim` on arm64 | Works |

Random vectors test speed, not search quality.

## Python and FastAPI integration

The standard `sqlite3` module in WAL mode, called in a thread pool, behind
`VectorIndex`, `KeywordIndex` and repository interfaces. Schema changes are numbered SQL
migration files. The Python build must allow loadable extensions: uv-managed Python and
the official Docker image do; a system Python used on this machine did not.

## Tradeoffs and limitations

- Exact search grows linearly with the size of a version.
- One writer at a time, so writes are short batches and there is one server process.
- Path filtering through row ids is much slower than partition filtering.
- Two-character searches find nothing in a trigram index; short names use the symbol table.
- A pre-1.0 extension may change its format; the version is pinned.
- Data is not encrypted by the application. It relies on disk encryption.

## Future migration

PostgreSQL with pgvector for multiple users, or Qdrant for large collections. Both sit
behind the same interfaces; a re-index repopulates them.

## Consequences

All data, including vectors, is one file that is easy to back up and delete. Only one
server process can be run.

## Reconsideration criteria

- Search of the largest supported repository takes over 500 ms.
- More than one server process or user is needed.
- Total vectors pass about 500,000.

## Measured results (2026-12-02)

With ten repositories, one of 2,000 files and 69,690 lines, reads took 2 to 13 ms (173 ms at
most) and deleting that repository took about 6 s. Vector and keyword search ran inside the
same file with no separate service.
