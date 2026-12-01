# LLD G: answering and citation check

Prompt rules, check rules and injection controls are in
[retrieval and answers](../retrieval-and-answers.md). Model:
[decision 0001](../../decisions/0001-llm-provider-and-model.md).

## Sequence

```mermaid
sequenceDiagram
  participant H as Question service
  participant C as Context builder
  participant M as AnswerModel
  participant K as Citation checker
  H->>C: candidates, history, question
  C-->>H: request and block-to-line map
  H->>M: stream
  loop while writing
    M-->>H: text
    H-->>H: relay as unverified delta
    M-->>H: citations (held back)
  end
  M-->>H: stop reason
  H->>K: text, citations, map, evidence
  K-->>H: outcome, valid citations, unsupported spans
  H-->>H: save, then send result
```

## Outcome

```mermaid
flowchart TB
  S{Stop reason} -->|refusal| FAIL[No answer saved, question failed]
  S -->|end or limit| N{Model says documents do not answer?}
  N -->|yes| NE[not_enough_evidence]
  N -->|no| CHK[Drop invalid citations]
  CHK --> ANY{Statements about the repository with no valid citation at all?}
  ANY -->|yes| NE
  ANY -->|no| UN{Any unsupported block?}
  UN -->|yes| PART[partly_supported]
  UN -->|no| OK[answered]
```

An output limit marks the answer truncated.

## Discarded answers

```mermaid
flowchart TB
  W[Answer being written] -->|re-indexed| RC[repository_changed, discard]
  W -->|repository deleted| NF[not_found, discard]
  W -->|declined| MR[model_refused, discard]
  W -->|stopped or restart| ST[question stopped]
  RC & NF & MR --> KEEP[Question kept, nothing else saved]
```

## Contracts

| Part | Responsibility |
| --- | --- |
| `ContextBuilder` | Budgets, merging, documents, line map |
| `AnswerModel` | Stream text, citations, usage and stop reason |
| `CitationChecker` | Pure function: input above, `CheckedAnswer` out |

**Stages:** all in stage 2.
