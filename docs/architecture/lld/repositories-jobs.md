# LLD C: repositories and jobs

## Job lifecycle

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running: worker takes it
  queued --> cancelled: repository deleted
  running --> succeeded: version published
  running --> failed: error or restart
  running --> cancelled: repository deleted
  succeeded --> [*]
  failed --> [*]
  cancelled --> [*]
```

Users cannot cancel a run in the first release. `cancelled` happens only on deletion.

## Stages shown on screen

`queued` (waiting), then `fetching`, `extracting`, `discovering`, `analysing`, `chunking`,
`embedding`, `publishing`. These are the only stage names, in the API and the interface.

## Re-index and delete

```mermaid
sequenceDiagram
  participant API
  participant R as Repository service
  participant W as Worker
  participant DB
  API->>R: re-index
  R->>DB: refuse if a job is queued or running
  R->>DB: create job and staging version
  W->>DB: build staging version
  alt success
    W->>DB: publish in one transaction, remove old version
  else failure
    W->>DB: remove staging version, keep current
  end
  API->>R: delete
  R->>DB: set delete_requested_at
  R->>W: stop active job and wait
  R->>DB: delete all rows, vectors and keywords in one transaction
```

## Parts

| Part | Responsibility |
| --- | --- |
| `RepositoryService` | Create, duplicate check, list, re-index, delete, derived state |
| `JobQueue` | Persisted queue, one running job |
| `IngestionRunner` | Runs the stages, writes progress, checks for a stop between batches |
| Startup recovery | Marks `running` jobs failed as interrupted, removes staging data, finishes requested deletions and marks `pending` questions `stopped` |
| Cleanup | Removes uploads and work folders after jobs, on delete and at startup |
| Shutdown | Closes answer streams, marks the running job interrupted, closes the database |

Reasons for this design: [decision 0006](../../decisions/0006-background-jobs.md).

**Stages:** 1 adds create, progress, recovery and delete. 3 adds re-index.
