# 0006: Background job processing

**Status**: Accepted by the owner on 2026-12-01. **Date**: 2026-11-30

## Context

Indexing takes minutes. It needs progress, stopping on deletion (user cancel is a later
stage), one job at a time, and a clean result after a restart.

## Decision drivers

No extra services, visible state, restart safety, little code.

## Options considered

| Option | Extra service | Persisted state | Notes |
| --- | --- | --- | --- |
| In-process asyncio worker with a jobs table | None | Yes, ours | A restart stops the running job |
| FastAPI `BackgroundTasks` | None | No | No status, cancel or recovery |
| Huey with SQLite | A worker process | Yes | Second process to run |
| ARQ | Redis and a worker | Yes | More infrastructure |
| Celery or RQ | Broker and workers | Yes | Far more than needed |

All are free. All run locally.

## Chosen approach

One asyncio worker started with the application takes jobs from the `ingestion_job` table.
Blocking work runs in threads. Progress is written to the job row and the interface polls
it. A stop request, raised when the repository is deleted, is checked between stages and
batches. At startup, jobs left `running`
are marked failed as interrupted and their staged data is removed; queued jobs resume.

## Tradeoffs and limitations

- Only one application process is supported.
- Parsing competes with request handling for CPU.
- Interrupted jobs restart from the beginning, by user action.

## Future migration

The job interface (`enqueue`, `stop`, `status`) can be backed by a real queue and
separate workers.

## Consequences

Nothing extra is deployed. A restart loses the progress of the running job.

## Reconsideration criteria

Several users, parallel indexing, or more than one server process.

## Measured results (2026-12-02)

One job at a time was enough for the capacity run: a 2,000-file repository took 282 s while
nine smaller ones were already done. Interrupted jobs are marked failed at the next start (unit tests).
A question waiting during a container restart was marked stopped (tried).
