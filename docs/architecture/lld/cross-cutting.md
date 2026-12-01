# LLD J: providers, logs and security

Details: [security](../../operations/security.md),
[observability](../../operations/observability.md),
[configuration](../../reference/configuration.md).

## Provider adapters

```mermaid
flowchart LR
  SVC[Services] --> IF[Embedder, Reranker, AnswerModel]
  IF --> REAL[Voyage and Claude adapters]
  IF --> FAKE[Fakes in tests]
  REAL --> POL[Timeouts, limited retries, usage report]
  POL --> OUT[External services]
  CFG[Settings] --> REAL
```

Adapters turn vendor errors into the application's error codes and report token usage.
Only redacted text can reach them, because redaction happens before storage.

## Trace through the system

```mermaid
flowchart LR
  T[trace id] --> A[request] --> B[plan] --> C[retrieved] --> D[reranked] --> E[generated] --> F[checked]
```

## Security boundaries

```mermaid
flowchart LR
  subgraph UNTRUSTED[Untrusted]
    REPO[Repository content]
    Q[Questions]
    BROWSER[Other websites]
  end
  REPO --> SAFE[Safe extraction and redaction] --> APP[Application]
  Q --> VAL[Validation] --> APP
  BROWSER --> HO[Host and origin checks] --> APP
  APP --> EXT[External services: redacted text only]
```

**Stages:** 1 adds settings, logs, health, errors and the embedding adapter. 2 adds the
rerank and answer adapters and the injection controls.
