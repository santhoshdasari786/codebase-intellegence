# LLD F: retrieval

Budgets and behaviour are in [retrieval and answers](../retrieval-and-answers.md). Method:
[decision 0007](../../decisions/0007-retrieval-and-reranking.md).

## Flow

```mermaid
flowchart TB
  Q[Question] --> FIRST{Follow-up?}
  FIRST -->|no| RULES[Rules: identifiers, paths, intent]
  FIRST -->|yes| RW[Model rewrite to SearchPlan]
  RW -->|fails| RULES
  RULES --> PLAN[SearchPlan]
  RW --> PLAN
  V[Current version id from the server] --> EX
  PLAN --> EX[Exact names]
  PLAN --> KW[Keyword BM25]
  PLAN --> VEC[Meaning: vectors]
  PLAN --> FACTS[Endpoint, dependency, import facts]
  EX & KW & VEC --> RRF[Rank fusion, top 40]
  RRF --> RR[Rerank, keep exact definitions]
  FACTS --> OUT
  RR --> GATE{Enough evidence?}
  GATE -->|no| NE[Not enough evidence, closest files, tips]
  GATE -->|yes| OUT[Candidates to context]
```

## Contract

`Retriever.search(version_id, plan) -> RetrievalResult` with ordered candidates (path,
lines, methods, scores), a decision and closest files. The result also feeds the answer
trace. `version_id` is required and never comes from user or file text.

## Failures

Embedding failure, or a configured model that differs from the version's: exact and keyword
only, and a mismatch suggests re-indexing. Embedding failure includes timeouts. Rerank failure: fusion order, and the score
gate is skipped. Either sets `search_limited`, which the interface shows (ES-019). A filter
inferred by the model that returns nothing is dropped.

**Stages:** 2 adds retrieval. 4 adds facts as evidence.
