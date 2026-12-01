# Observability

Structured JSON logs through `structlog`, to standard output. Every request and job has a
`trace_id`, returned in errors and stored on messages and jobs.

| Event | Fields |
| --- | --- |
| `job.stage` | repository, job, stage, counts, duration |
| `job.finished` | status, error code, totals |
| `question.planned` | rewritten query, identifiers, filters, intent |
| `question.retrieved` | candidate ids, paths, lines, ranks and scores per method |
| `question.reranked` | kept ids, scores, threshold, decision |
| `question.generated` | provider, model, prompt version, tokens, stop reason, fallback use, first text and total time, estimated cost |
| `question.checked` | citations valid and removed, unsupported blocks, outcome |
| `question.answered`, `question.stopped`, `question.failed` | outcome, or stop cause or error code with usage so far |
| `question.rewrite_failed`, `search.limited` | error code, and the search step skipped |
| `question.recovered` | questions marked stopped at startup |
| `job.embedded` | pieces, tokens, model |
| `provider.retry` | service, attempt, wait |
| `provider.failed` | service, error type |

Logs hold identifiers, paths and line numbers, not file content, answers or keys. Question
text is logged only at debug level. One `trace_id` follows a question from retrieval to
answer.

The same facts that explain an answer are saved as its answer trace and shown in "How
this was found", with token usage and estimated cost.

Health: `/api/v1/health` (process) and `/api/v1/ready` (database, vector extension,
configuration). On shutdown, streams are closed, the running job is marked interrupted and
the database is closed.

Metrics and distributed tracing are not planned for the MVP.
