# REST API

Accepted contract. Once built, the OpenAPI document at `/openapi.json` is generated from
these Pydantic models and the frontend types are generated from it.

Base path `/api/v1`. JSON unless noted. No authentication: single local user. Paged lists take
`limit` (default 30, maximum 100) and `cursor`.

## Endpoints

| Method and path | Request | Success | Errors |
| --- | --- | --- | --- |
| `GET /health` | | 200 `Health` | |
| `GET /ready` | | 200 `Readiness` | 503 `Readiness` |
| `GET /system` | | 200 `SystemInfo` | |
| `GET /repositories` | `cursor?`, `limit?` | 200 `Page[Repository]` | |
| `POST /repositories/github` | `GitHubRepositoryCreate` | 202 `Repository` | 400, 404, 409, 422, 429, 502 |
| `POST /repositories/zip` | multipart `file`, `name?` | 202 `Repository` | 400, 409, 413, 422 |
| `GET /repositories/{id}` | | 200 `Repository` | 404 |
| `DELETE /repositories/{id}` | | 204 | 404 |
| `POST /repositories/{id}/reindex` | GitHub only | 202 `Repository` | 404, 409, 429, 502 |
| `POST /repositories/{id}/reindex/zip` | multipart `file` | 202 `Repository` | 400, 404, 409, 413 |
| `GET /repositories/{id}/files` | | 200 `FileTree` | 404, 409 |
| `GET /repositories/{id}/files/{file_id}` | | 200 `FileDetail` | 404 |
| `GET /repositories/{id}/skipped-files` | `reason?`, page | 200 `Page[SkippedFile]` | 404, 409 |
| `GET /repositories/{id}/symbols` | `q`, `kind?`, page | 200 `Page[Symbol]` | 404, 409 |
| `GET /repositories/{id}/endpoints` | `q?`, `method?`, page | 200 `EndpointPage` | 404, 409 |
| `GET /repositories/{id}/dependencies` | `q?`, `scope?`, page | 200 `Page[Dependency]` | 404, 409 |
| `GET /repositories/{id}/dependencies/{dependency_id}/files` | page | 200 `Page[ImportRef]` | 404 |
| `GET /repositories/{id}/files/{file_id}/relationships` | | 200 `Relationships` | 404 |
| `GET /repositories/{id}/conversations` | page | 200 `Page[Conversation]` | 404 |
| `POST /repositories/{id}/conversations` | `ConversationCreate` | 201 `Conversation` | 404, 409 |
| `GET /conversations/{id}` | | 200 `Conversation` | 404 |
| `GET /conversations/{id}/messages` | `cursor?`, `limit?` (default 30), newest first | 200 `Page[Message]` | 404 |
| `PATCH /conversations/{id}` | `ConversationUpdate` | 200 `Conversation` | 404, 422 |
| `DELETE /conversations/{id}` | | 204 | 404 |
| `GET /conversations/{id}/messages/{message_id}/trace` | | 200 `AnswerTrace` | 404 |
| `POST /conversations/{id}/messages` | `QuestionCreate` | 200 event stream | 404, 409, 422, 503 |

Both ZIP routes check the archive before storing anything. A re-index with a ZIP that
identifies another repository returns `409 duplicate_repository`.

Progress is read by polling `GET /repositories/{id}` while a job is active.
Confirmation of deletion happens in the interface.

## Requirements served

| Operations | Requirements |
| --- | --- |
| `/health`, `/ready` | FR-047 |
| `/system` | FR-045, NFR-005 |
| Repository list and read | FR-004, FR-005, FR-051 |
| Add by link or ZIP | FR-001 to FR-003, FR-006, FR-009 |
| Delete | FR-044 |
| Re-index | FR-042 |
| Files and symbols | FR-036, FR-039 |
| Skipped files | FR-012 |
| Endpoints | FR-017, FR-037 |
| Dependencies and relationships | FR-018, FR-019, FR-038 |
| Conversations and messages | FR-040, FR-041, FR-043 |
| Ask (event stream) | FR-025 to FR-035, FR-050 |
| Trace | FR-048, FR-049 |

## Schemas

Design notation, not application code. Response models forbid extra fields. The generated
OpenAPI document names a few of them differently: the trace's parts are `PlanRecord`,
`CandidateRecord`, `CitationCheckRecord` and `UsageRecord`, and the event data are `StartedData`,
`StageData` and `DeltaData`. Every route above exists in the document, and every route in
the document is above (checked on 2026-12-02).

```python
Stage = Literal["fetching", "extracting", "discovering", "analysing",
                "chunking", "embedding", "publishing"]
SkipReason = Literal["vcs", "dependency_dir", "build_output", "binary", "generated",
                     "minified", "ignored", "secret_file", "too_large", "encoding",
                     "lfs_pointer", "link"]
FileKind = Literal["source", "test", "docs", "config", "manifest", "other"]
SymbolKind = Literal["module", "class", "function", "method", "interface", "type",
                     "enum", "constant"]
Outcome = Literal["answered", "partly_supported", "not_enough_evidence"]

class Limits(BaseModel):
    max_zip_bytes: int
    max_extracted_bytes: int
    max_archive_files: int
    max_indexable_files: int
    max_file_bytes: int
    max_expansion_ratio: int
    max_question_chars: int

class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None

class GitHubRepositoryCreate(BaseModel):
    url: str          # https://github.com/{owner}/{repo}
    ref: str | None = None

class JobStatus(BaseModel):
    id: UUID
    kind: Literal["index", "reindex"]
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    stage: Stage | None
    progress_done: int
    progress_total: int
    error: ErrorBody | None

class VersionSummary(BaseModel):
    revision: str
    indexed_at: datetime
    languages: dict[str, int]
    files_indexed: int
    skipped: dict[SkipReason, int]
    symbols: int
    endpoints: int
    dependencies: int
    redactions: int
    parse_problems: int              # files partly or not parsed, and unreadable manifests
    suggested_questions: list[str]   # at most 4, built by fixed rules

class Repository(BaseModel):
    id: UUID
    name: str
    source_type: Literal["github", "zip"]
    source_url: str | None
    ref: str | None
    state: Literal["queued", "indexing", "ready", "failed"]
    current: VersionSummary | None
    latest_job: JobStatus | None
    created_at: datetime

class FileNode(BaseModel):
    id: UUID
    path: str
    language: str | None
    parse_status: Literal["parsed", "partial", "not_parsed"]

class FileTree(BaseModel):          # at most 2,000 files, so not paged
    files: list[FileNode]

class Symbol(BaseModel):
    id: UUID
    name: str
    qualified_name: str
    kind: SymbolKind
    file_id: UUID
    path: str
    line_start: int
    line_end: int

class FileDetail(FileNode):
    content: str
    line_count: int
    redaction_count: int
    symbols: list[Symbol]

class SkippedFile(BaseModel):
    path: str
    reason: SkipReason

class Endpoint(BaseModel):
    id: UUID
    framework: Literal["fastapi", "flask", "express"]
    method: str
    path: str
    resolved: bool
    handler: str | None
    file_id: UUID
    file_path: str
    line_start: int
    line_end: int

class EndpointPage(Page[Endpoint]):
    supported_frameworks: list[str]

class Dependency(BaseModel):
    id: UUID
    name: str
    ecosystem: Literal["pypi", "npm"]
    constraint: str | None
    scope: Literal["runtime", "development", "optional", "peer"]
    manifest_path: str
    manifest_file_id: UUID
    line_start: int | None
    line_end: int | None

class ImportRef(BaseModel):
    file_id: UUID
    path: str
    line_start: int
    line_end: int
    raw_target: str
    resolution: Literal["file", "package", "stdlib", "unresolved"]
    target_file_id: UUID | None   # when the target is in the repository
    target_path: str | None

class Relationships(BaseModel):
    imports: list[ImportRef]
    imported_by: list[ImportRef]

class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)

class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)

class Conversation(BaseModel):
    id: UUID
    repository_id: UUID
    title: str
    updated_at: datetime

class Citation(BaseModel):
    ordinal: int
    answer_start: int
    answer_end: int
    file_path: str
    file_id: UUID | None      # None when stale
    line_start: int
    line_end: int
    excerpt: str
    stale: bool

class Span(BaseModel):
    start: int
    end: int

class Message(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    status: Literal["pending", "done", "stopped", "failed"]
    outcome: Outcome | None
    citations: list[Citation]
    unsupported_spans: list[Span]
    closest_files: list[str]
    tips: list[Literal["use_exact_name", "remove_filters", "open_closest_file"]]
    truncated: bool
    search_limited: bool
    history_trimmed: bool           # older turns were left out
    created_at: datetime

class SearchFilters(BaseModel):
    languages: list[str] = []
    path_prefix: str | None = None
    file_kinds: list[FileKind] = []
    symbol_kinds: list[SymbolKind] = []

class QuestionCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    filters: SearchFilters | None = None
    endpoint_id: UUID | None = None
    retry_of: UUID | None = None

class TraceCandidate(BaseModel):
    path: str
    line_start: int
    line_end: int
    methods: list[Literal["exact", "keyword", "semantic", "facts"]]
    rank: int
    score: float | None
    used: bool

class SearchPlan(BaseModel):
    query: str
    identifiers: list[str]
    filters: SearchFilters
    intent: Literal["code", "endpoints", "dependencies", "relationships"]

class CallUsage(BaseModel):
    service: Literal["rewrite", "embedding", "rerank", "answer"]
    model: str
    input_tokens: int
    output_tokens: int

class CitationCheck(BaseModel):
    kept: int
    removed: int
    unsupported_blocks: int

class AnswerTrace(BaseModel):
    message_id: UUID
    plan: SearchPlan
    candidates: list[TraceCandidate]
    citation_check: CitationCheck | None   # None when no answer was generated
    usage: list[CallUsage]
    estimated_cost_usd: Decimal | None
    timings_ms: dict[str, int]

class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, str | int] = {}
    trace_id: str

class Health(BaseModel):
    status: Literal["ok"]

class Readiness(BaseModel):
    ready: bool
    # database, vector_search, search_service, answer_service
    checks: dict[str, Literal["ok", "failed", "not_configured"]]

class SystemInfo(BaseModel):
    llm_model: str
    embedding_model: str
    sends_code_externally: bool
    questions_enabled: bool
    missing_settings: list[str]
    limits: Limits
    supported_languages: list[str]
    supported_frameworks: list[str]
```

`Readiness` checks the database, the vector extension and that keys are configured. It
does not call paid services. With the subscription, answers count as
configured when the `claude` program is found and either a token is set or this machine
has a Claude sign-in; whether that sign-in is still valid is not checked.

## Question event stream

Server-sent events. One answer per conversation at a time (`409` otherwise). Closing the
connection stops the answer.

| Event | Data | Meaning |
| --- | --- | --- |
| `started` | `question_id`, `trace_id` | Question saved |
| `stage` | `understanding`, `retrieving`, `generating`, `checking` | Progress |
| `delta` | `text` | Unverified answer text |
| `result` | `Message` | Checked answer; replaces the streamed text |
| `error` | `ErrorBody` | Question kept; partial text is not saved |

Exactly one `result` or `error` ends a stream. When the server is told to stop, open
streams end with `answer_service_unavailable`.

`retry_of` names a stopped or failed question in the same conversation. The saved question
is asked again and the sent `content` must be valid but is not used. A second question
while an answer is being written gets `409 invalid_request`.

## Errors

All errors use `ErrorBody`. Unexpected errors give `internal_error` and the trace id only.

| Code | HTTP | Spec scenario |
| --- | --- | --- |
| `invalid_repository_url` | 422 | ES-001 |
| `repository_unavailable` | 404 | ES-002 |
| `ref_not_found` | 404 | ES-021 |
| `source_fetch_failed`, `source_rate_limited` | 502, 429 | ES-003 |
| `invalid_archive` | 400 | ES-004 |
| `unsafe_archive` | 400 | ES-005 |
| `limit_exceeded` | 413 or job error | ES-006 |
| `no_indexable_files` | job error | ES-007 |
| `indexing_failed`, `indexing_interrupted` | job error | ES-009 |
| `duplicate_repository` (details: `repository_id`) | 409 | ES-010 |
| `answer_service_unavailable` | event `error` | ES-011 |
| `search_service_unavailable` | job error | ES-019 |
| `not_configured` | 503 | ES-012 |
| `question_invalid` | 422 | ES-015 |
| `invalid_retry` (`retry_of` is not a stopped or failed question here) | 422 | ES-015 |
| `unknown_endpoint` (`endpoint_id` is not in the current version) | 422 | ES-016 |
| `repository_not_ready`, `not_found` | 409, 404 | ES-016 |
| `job_in_progress` | 409 | ES-017 |
| `model_refused` | event `error` | ES-020 |
| `repository_changed` | event `error` | ES-022 |
| `internal_error` | 500 | ES-018 |
| `invalid_request` (malformed input, unsupported method) | 422, 405 | |
| `forbidden_request` (host or origin refused) | 400, 403 | AC-18 |

ES-008, ES-013 and ES-014 are normal results, reported in the summary or the message. ES-019
during a question is reported by `search_limited` on the answer.

## Request protection

The server binds to the local machine, accepts only configured `Host` names, and rejects
state-changing requests whose `Origin` is not its own, so another website open in the
browser cannot drive it. Cross-origin access is off.
