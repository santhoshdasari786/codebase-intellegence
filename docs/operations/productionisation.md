# Productionisation, scaling and cloud

This page answers brief item c. Part 1 is the architecture as built. Part 2 is a proposal:
what would have to change to serve many users on a cloud provider, and the order I would
do it in. Nothing in part 2 is built or tested; the numbers in part 1 are measured.

## 1. The architecture today

```mermaid
flowchart LR
  U([Browser]) -->|REST and event stream| APP
  subgraph HOST["One container, one volume"]
    APP["FastAPI process<br/>API + built web app"]
    W["Job worker<br/>(in the same process)<br/>one indexing job at a time"]
    DB[("SQLite file, WAL<br/>data + FTS5 keywords<br/>+ sqlite-vec vectors")]
    APP --- W
    APP --> DB
    W --> DB
  end
  W --> GH[GitHub]
  W --> VOY[Voyage<br/>embeddings and rerank]
  APP --> VOY
  APP --> LLM[Claude]
```

- One Python process serves the API and the built web app. One background worker inside
  it runs one indexing job at a time.
- All data is one SQLite file in WAL mode, with FTS5 for keywords and sqlite-vec for
  vectors, plus temporary files for uploads, in one volume.
- No sign-in. The port is published on `127.0.0.1`; other host names and other websites
  are refused.
- Redacted code goes to Voyage, and evidence plus the question go to Claude. Nothing runs
  repository code.
- Answers use a Claude subscription token (one person's own use) or an Anthropic API key.
- Logs are JSON with a trace id. There are health and readiness routes. There are no
  metrics or tracing backend.

This is the right shape for one user: few moving parts, nothing to operate, and a
repository's data can be deleted by overwriting one file's rows. The same simplicity is
what limits it.

### Measured

| Fact | Value | Where |
| --- | --- | --- |
| Indexing 500 files | 148 s | phase 5 |
| Indexing 2,000 files (69,690 lines) | 282 s | [evaluation](../quality/evaluation.md#capacity-2026-12-02) |
| Reads on a 2,000-file repository | 2 to 13 ms usual, 173 ms at most | same |
| Deleting a 2,000-file repository | about 6 s | phase 5 |
| First text of an answer, 90th percentile | 5.8 s | evaluation |
| Cost of a question at list prices | about $0.015 (Opus), $0.007 (Sonnet), $0.0005 (Haiku) | evaluation |
| Image size | 1.05 GB | clean build |

Indexing time is mostly waiting for Voyage, not computing, so it scales with outside
rate limits more than with CPU.

### What breaks first

In the order I expect to hit them with more users:

1. **Claude and Voyage limits and cost.** A subscription token is for personal use and
   already stopped a model comparison after 9 answers. Many users need an API key, quotas
   and a budget per user.
2. **The single worker.** One large indexing run delays every queued repository.
3. **State inside the process.** The job worker and the list of open answers live in
   memory, so a second server process would not know about the first one's work.
4. **One SQLite file.** Writers are serialised, the file sits on one disk, and every
   instance would need the same disk.
5. **No sign-in or ownership.** Every repository is visible to everyone who can reach it.
6. **Disk growth.** The database holds redacted code, its pieces and their search data.

## 2. Proposal: how I would scale it

### Principles

- Scale in steps, and stop at the first step that meets the real need. Each step is
  justified by a measured problem, not by what a hyper-scaler offers.
- Keep one codebase and one deployable image. Split a service only when a part needs to
  scale or fail on its own (indexing is the first candidate; the rest is not).
- Swap behind the interfaces that already exist. `VectorIndex`, `KeywordIndex`,
  `JobControl`, `Embedder`, `Reranker` and `AnswerModel` are interfaces
  ([high-level design](../architecture/overview.md#interfaces-that-tests-replace)), so
  most steps replace an implementation and leave the services alone.
- Keep the isolation rule. Every search takes a version id from the server's own
  repository record; with users, a tenant id is added next to it and checked in one place.

### Target architecture

```mermaid
flowchart TB
  U([Browser]) --> CDN[CDN: static web app]
  U --> LB[Load balancer, TLS]
  LB --> API1[API instance]
  LB --> API2[API instance]
  IDP[Identity provider<br/>OIDC] -.-> LB
  API1 & API2 --> PG[("PostgreSQL + pgvector<br/>(or managed vector store)<br/>data, keywords, vectors, jobs")]
  API1 & API2 --> RD[(Redis<br/>open answers, rate limits)]
  API1 & API2 --> Q[[Job queue]]
  Q --> WK1[Index worker]
  Q --> WK2[Index worker]
  WK1 & WK2 --> PG
  WK1 & WK2 --> OBJ[(Object storage<br/>uploads, downloads)]
  WK1 & WK2 --> GH[GitHub]
  API1 & API2 & WK1 & WK2 --> VOY[Voyage]
  API1 & API2 --> LLM[Claude API]
  API1 & API2 & WK1 & WK2 -.-> OBS[Logs, metrics, traces]
  SEC[Secrets manager] -.-> API1 & WK1
```

### Steps

| Step | Goal | What changes | Trigger to start |
| --- | --- | --- | --- |
| 0. Harden the single node | Safe to run for a small team | Sign-in (OIDC) and an owner on every repository; API key for Claude; per-user rate limits and a cost cap; metrics endpoint; scheduled backups of the volume; HTTPS in front | Anyone besides me uses it |
| 1. Separate the worker | Indexing no longer blocks answers | Run the same image in two modes (`api`, `worker`) sharing the volume or object storage; queue becomes a table with `SELECT ... FOR UPDATE SKIP LOCKED`, or a managed queue; several workers with a per-repository lock | Queue wait is noticeable, or indexing slows reads |
| 2. Move state out of the process and out of SQLite | Run more than one API instance | PostgreSQL for data and jobs; pgvector for vectors and Postgres full-text (or a managed search service) behind the existing index interfaces; Redis for open answers and rate limits; uploads and downloads in object storage; migrations stay numbered SQL | One instance is not enough, or a second region or zone is wanted |
| 3. Cloud operations | Run it without babysitting | Container service or Kubernetes; autoscale API on requests and workers on queue depth; infrastructure as code; CI/CD with image scan and staged rollout; managed secrets; dashboards and alerts | Step 2 is done |

Steps 0 and 1 are small and keep SQLite. Step 2 is the real rewrite of the storage layer
and the one to postpone until measurements ask for it. SQLite with a single API instance
and separate workers on one fast disk carries a surprising amount of read traffic: reads
on 2,000 files took 173 ms at most.

### Mapping to a hyper-scaler

The design is provider-neutral. Pick the provider the organisation already uses.

| Need | AWS | GCP | Azure | Cloudflare |
| --- | --- | --- | --- | --- |
| Run the API image | ECS Fargate or App Runner | Cloud Run | Container Apps | Containers (or Workers for the edge only) |
| Run index workers | ECS tasks scaled on queue depth | Cloud Run jobs | Container Apps jobs | Queues consumers |
| Relational + vector | RDS or Aurora PostgreSQL with pgvector | Cloud SQL or AlloyDB with pgvector | Azure Database for PostgreSQL with pgvector | D1 plus Vectorize (a different model; needs a rewrite of the index implementations) |
| Queue | SQS | Pub/Sub or Cloud Tasks | Service Bus | Queues |
| Cache and state | ElastiCache | Memorystore | Azure Cache for Redis | Durable Objects or KV |
| Files | S3 | Cloud Storage | Blob Storage | R2 |
| Static web app | S3 + CloudFront | Cloud Storage + CDN | Static Web Apps | Pages |
| Sign-in | Cognito or any OIDC | Identity Platform | Entra ID | Access |
| Secrets | Secrets Manager | Secret Manager | Key Vault | Secrets Store |
| Telemetry | CloudWatch, X-Ray, or OpenTelemetry to a vendor | Cloud Logging and Trace | Monitor and Application Insights | Workers Logs |

Streaming answers use server-sent events, so the load balancer must allow long-lived
responses (idle timeouts above the 120 second answer limit) and the API must not buffer.
No sticky sessions are needed once open answers live in Redis.

### Cross-cutting work

- **Security.** Sign-in and per-user ownership; a tenant id on every query; private
  networking to the database; a secrets manager instead of `.env`; a web application
  firewall; keep the existing safe-unpacking limits and secret removal; add an egress
  allow list for the GitHub download so it cannot reach internal addresses.
- **Privacy.** Code leaves the machine for Voyage and Claude. A company deployment needs
  the providers' no-retention terms, or private endpoints (for example Claude through
  Bedrock or Vertex AI), or a self-hosted embedding model. Delete must also reach
  backups on a stated schedule.
- **Cost.** Per-user and per-repository budgets from the saved usage records; cache
  embeddings by content hash so re-indexing unchanged files is free (re-indexing rebuilds
  everything today); choose the model per question type, since Sonnet and Haiku cost about
  a half and a thirtieth as much.
- **Reliability.** Retries with backoff and a circuit breaker around Voyage and Claude;
  idempotent job steps so a worker crash resumes (startup recovery exists for one
  process); backups with a tested restore; a recovery point and time agreed with users.
- **Observability.** Keep the JSON logs and trace id. Add metrics (queue depth, indexing
  time, first-text time, citation failures, declines, cost) and distributed traces across
  API, queue and worker. Alert on first-text time against the 5 second target and on
  failure rates.
- **Quality.** Keep the evaluation suite as a release gate: run retrieval and answer
  checks in CI against a fixed question set, and compare any change of model, piece size
  or cut-off before it ships. Judging correctness (T163) comes first.
- **Delivery.** CI builds, scans and tests the image; staging environment with real
  services and a small repository; blue-green or rolling release; database migrations run
  as a separate step.

### Order I would work in

1. Measure: add metrics and run a load test with 10 to 50 simulated users on one node, to
   see which of the six breakages above comes first.
2. Step 0, because without sign-in and cost limits nothing else is safe to expose.
3. Step 1 if the queue wait shows up, since it is the cheapest to do and removes the
   worst user-visible delay.
4. Step 2 only when one API instance cannot carry the load or availability matters.
5. Step 3 alongside step 2, because those changes need the cloud tooling anyway.

### What this does not answer

Real numbers depend on how many people and how large the repositories are; I have
measured one user on one machine. If the target is a handful of colleagues, step 0 and
step 1 are enough and the rest is not worth building.

Decisions that would change the plan: whether repositories are shared between users,
whether code may leave the organisation, and whether a Claude subscription or an API key
pays for answers.
