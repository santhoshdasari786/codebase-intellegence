# Data model

One SQLite database. Identifiers are text UUIDs unless noted; times are UTC. Foreign keys
are on and cascade from `repository`. Schema changes are numbered SQL migrations.

```mermaid
erDiagram
  repository ||--o{ repository_version : has
  repository ||--o{ ingestion_job : has
  repository ||--o{ conversation : has
  repository_version ||--o{ file : contains
  repository_version ||--o{ dependency : declares
  file ||--o{ symbol : defines
  file ||--o{ chunk : split_into
  file ||--o{ endpoint : defines
  file ||--o{ import_edge : imports
  chunk ||--|| chunk_vector : embedded_as
  chunk ||--|| chunk_fts : indexed_as
  conversation ||--o{ message : holds
  message ||--o{ citation : cites
  message ||--o| answer_trace : explained_by
```

## Tables

**repository**: `id`, `name`, `source_type` (`github`, `zip`), `source_key` (unique:
`owner/repo@ref` with owner and repository lower-cased and the ref as given, or ZIP hash), `source_url?`, `ref?`, `current_version_id?`,
`delete_requested_at?`,
`created_at`, `updated_at`.

**repository_version**: `id` (integer, used as the vector partition), `repository_id`,
`status` (`staging`, `current`), `revision` (commit or ZIP hash), `embedding_model`,
`embedding_dimensions`, `indexed_at?`, `summary` (JSON: language counts, files indexed,
skip counts, symbol, endpoint and dependency counts, redactions, parse problems and
suggested questions).

**ingestion_job**: `id`, `repository_id`, `version_id?`, `kind` (`index`, `reindex`),
`status` (`queued`, `running`, `succeeded`, `failed`, `cancelled`), `stage?`,
`progress_done`, `progress_total`, `error_code?`, `error_message?`, `error_details?`
(JSON, such as limit name, limit and actual value), `trace_id`,
`created_at`, `started_at?`, `finished_at?`. At most one queued or running job per
repository (partial unique index).

**file**: `id`, `version_id`, `path`, `language?`, `kind` (`source`, `test`, `docs`,
`config`, `manifest`, `other`), `size_bytes`, `line_count?`, `status` (`indexed`,
`skipped`), `skip_reason?`, `parse_status` (`parsed`, `partial`, `not_parsed`),
`content?` (redacted; null when skipped), `redaction_count`. Unique (`version_id`, `path`).

**symbol**: `id`, `file_id`, `version_id`, `name`, `qualified_name`, `kind`,
`parent_id?`, `signature?`, `line_start`, `line_end`. Index (`version_id`, `name`).

**chunk**: `id` (integer), `version_id`, `file_id`, `symbol_id?`, `line_start`,
`line_end`, `language?`, `file_kind`, `symbol_kind?`, `content`, `token_estimate`.

**chunk_vector** (`vec0`): `chunk_id`, `version_id` partition key, `language`,
`file_kind`, `symbol_kind`, `embedding float[1024]` cosine. This is the embeddings store.

**chunk_fts** (FTS5, trigram): `rowid` = chunk id, `path`, `symbol_name`, `content`.

**dependency**: `id`, `version_id`, `name`, `normalized_name`, `ecosystem` (`pypi`,
`npm`), `constraint?`, `scope` (`runtime`, `development`, `optional`, `peer`),
`manifest_file_id`, `line_start?`, `line_end?`.

**endpoint**: `id`, `version_id`, `file_id`, `framework`, `method`, `path`, `resolved`,
`handler?`, `line_start`, `line_end`.

**import_edge**: `id`, `version_id`, `file_id`, `raw_target`, `target_file_id?`,
`dependency_id?`, `resolution` (`file`, `package`, `stdlib`, `unresolved`), `line_start`, `line_end`.

**conversation**: `id`, `repository_id`, `title`, `created_at`, `updated_at`.

**message**: `id`, `conversation_id`, `sequence`, `role` (`user`, `assistant`), `content`,
`status` (user: `pending`, `done`, `stopped`, `failed`), `outcome?` (assistant:
`answered`, `partly_supported`, `not_enough_evidence`), `unsupported_spans`
(JSON), `closest_files` (JSON), `tips` (JSON), `truncated`, `search_limited`, `history_trimmed`, `version_id?`, `model?`,
`prompt_version?`, `trace_id`, `created_at`.

**citation**: `id`, `message_id`, `ordinal`, `answer_start`, `answer_end`, `file_path`,
`line_start`, `line_end`, `excerpt`, `version_id`. No foreign key to the version or file,
so history survives a re-index; `stale` is computed when `version_id` is not current.

**answer_trace**: `message_id` (primary key, cascades), `search_plan` (JSON: query used,
identifiers, filters, intent), `candidates` (JSON: path, lines, method, rank, score, used),
`citation_check?` (JSON: kept, removed with reason, unsupported blocks; empty when no
answer was generated), `usage` (JSON: one
entry per external call with service, model and token counts), `estimated_cost_usd?`,
`timings` (JSON). It holds no instructions and no file content.

## Indexes

| Table | Index | Used by |
| --- | --- | --- |
| `repository` | unique `source_key`; `created_at` | Duplicate check, list |
| `ingestion_job` | partial unique active job per `repository_id`; (`status`, `created_at`) | Worker |
| `file` | unique (`version_id`, `path`) | Tree, resolution |
| `symbol` | (`version_id`, `name`); `file_id` | Search, file view |
| `chunk` | `version_id`; `file_id` | Retrieval, deletion |
| `endpoint` | (`version_id`, `path`); `file_id` | API explorer |
| `dependency` | (`version_id`, `normalized_name`) | Dependency explorer |
| `import_edge` | `file_id`; `target_file_id`; `dependency_id` | Relationships |
| `conversation` | (`repository_id`, `updated_at`) | List |
| `message` | unique (`conversation_id`, `sequence`) | Paged history |
| `citation` | `message_id` | Message view |

## Rules

- Searches always filter by `current_version_id`.
- Publishing a ZIP version copies its `revision` into `repository.source_key`. Before
  accepting a ZIP, it is compared with other repositories' keys and staging revisions.
- Publishing a version is one transaction: mark it current, update the repository.
  The previous version's rows are then removed, including vector and keyword rows.
- Virtual tables do not cascade, so deletion removes their rows explicitly in the same
  transaction. A test checks nothing remains.
- Deleted content is overwritten on disk (`secure_delete`), the keyword index is merged
  after a removal and the write-ahead log is emptied after a repository is deleted.
- `1 <= line_start <= line_end <= file.line_count`.

## Repository state

| Shown state | Condition |
| --- | --- |
| `queued` | No current version and the job is queued |
| `indexing` | No current version and the job is running |
| `ready` | A current version exists (a re-index job may be running) |
| `failed` | No current version and the last job failed or was cancelled |

A re-index request while a job is active is refused. Deleting sets `delete_requested_at`,
cancels any job, then removes everything. At startup, marked repositories are deleted and
questions still `pending` become `stopped`.
