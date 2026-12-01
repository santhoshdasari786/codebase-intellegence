# How the design grows

Each stage ends with a working application. Analysis for stage 4 may be built early, in
task phase 4, before its screens. In every diagram, **green is new in that
stage** and grey already exists. Update this page when a stage is finished or changes.

| Stage | Name | Task phases | You can | State |
| --- | --- | --- | --- | --- |
| 1 | Add and read | 1 to 5, add and progress screens | Add a repository and see what was indexed | Done on 2026-12-01 |
| 2 | Ask | 6, chat screens of 7 | Ask questions, check citations, see how an answer was found | Done on 2026-12-01; answer correctness not judged |
| 3 | Explore and manage | File, history and lifecycle parts of 5 and 7 | Browse files, keep and rename chats, re-index, delete | Done on 2026-12-01 |
| 4 | APIs and dependencies | Endpoint and dependency parts of 4, 5 and 7 | Explore endpoints, packages and imports | Done on 2026-12-01 |
| 5 | Finish | 8, 9 | Run it in a container with measured quality | Quality work done on 2026-12-02 apart from two open tasks; delivery in progress |
| Later | Not in the first release | none | Cancel a run, re-index only changes | Recorded only |

Stage 2 is the smallest useful release.

## Stage 1: add and read

```mermaid
flowchart TB
  WEB[Web app: add and progress] --> API[API] --> REPO[Repositories and jobs]
  REPO --> ING[Sources and safe ingestion] --> IDX[Parse, chunk, embed]
  ING --> GH[GitHub]
  IDX --> EMB[Voyage embeddings]
  IDX --> DB[(SQLite)]
  REPO --> DB
  classDef new fill:#b2f2bb,stroke:#2b8a3e,color:#000
  class WEB,API,REPO,ING,IDX,DB,GH,EMB new
```

Repository deletion is included from this stage in its basic form, because it is the only
way to stop a run.

## Stage 2: ask

```mermaid
flowchart TB
  WEB[Web app: chat, sources, how it was found] --> API[API]
  API --> REPO[Repositories and jobs] --> ING[Ingestion and indexing]
  ING --> DB[(SQLite)]
  API --> CONV[Conversations and answer trace]
  CONV --> ANS[Answering and citation check] --> RET[Retrieval]
  RET --> DB
  RET --> VOY[Voyage embeddings and rerank]
  ANS --> LLM[Claude API]
  CONV --> DB
  classDef new fill:#b2f2bb,stroke:#2b8a3e,color:#000
  classDef old fill:#e9ecef,stroke:#868e96,color:#000
  class CONV,ANS,RET,LLM new
  class WEB,API,REPO,ING,DB,VOY old
```

New for users: streamed answers, checked citations, "not enough evidence" with tips, the
"How this was found" view and estimated cost.

## Stage 3: explore and manage

```mermaid
flowchart LR
  WEB[Web app] --> API[API]
  API --> EXP[File and symbol explorer]
  API --> HIST[Chat history and rename]
  API --> LIFE[Re-index and delete]
  API --> ASK[Ask pipeline]
  EXP --> DB[(SQLite)]
  HIST --> DB
  LIFE --> ING[Ingestion and indexing] --> DB
  ASK --> DB
  classDef new fill:#b2f2bb,stroke:#2b8a3e,color:#000
  classDef old fill:#e9ecef,stroke:#868e96,color:#000
  class EXP,HIST,LIFE new
  class WEB,API,ASK,ING,DB old
```

New: re-index keeps the old version until the new one is complete, and older citations are
marked.

## Stage 4: APIs and dependencies

```mermaid
flowchart LR
  WEB[Web app] --> API[API]
  API --> APIX[API explorer]
  API --> DEPX[Dependency explorer]
  ING[Ingestion and indexing] --> EP[Endpoint extraction]
  ING --> DEP[Packages and imports]
  EP --> DB[(SQLite)]
  DEP --> DB
  APIX --> DB
  DEPX --> DB
  ASK[Ask pipeline] --> FACTS[Facts as evidence] --> DB
  classDef new fill:#b2f2bb,stroke:#2b8a3e,color:#000
  classDef old fill:#e9ecef,stroke:#868e96,color:#000
  class APIX,DEPX,EP,DEP,FACTS new
  class WEB,API,ING,ASK,DB old
```

Repositories added before this stage need a re-index to gain endpoints and dependencies.

## Stage 5: finish

```mermaid
flowchart LR
  subgraph C["Container on 127.0.0.1"]
    APP[Complete application] --> VOL[(Data volume)]
  end
  EVAL[Evaluation runner] --> APP
  EVAL --> REP[Quality report]
  APP --> LOGS[Structured logs]
  classDef new fill:#b2f2bb,stroke:#2b8a3e,color:#000
  classDef old fill:#e9ecef,stroke:#868e96,color:#000
  class C,VOL,EVAL,REP new
  class APP,LOGS old
```

A basic container and logging exist from stage 1. This stage completes and checks them.

## Later

```mermaid
flowchart LR
  JOBS[Job worker] -.-> CANCEL[Cancel a run, keep the repository]
  JOBS -.-> INCR[Re-index only changed files]
  classDef later fill:#fff,stroke:#868e96,stroke-dasharray:5,color:#000
  class CANCEL,INCR later
```

Moving either into a stage needs a specification change first.
