# Retrieval and answer evaluation

Run by hand with real providers, separately from unit tests. It costs money: about $4 for
a 30 question answer run on the default model (estimate).

## Layout

`backend/evals/` holds question files (YAML), a runner and dated reports.

## Question set

At least 30 questions over two or more fixture repositories, pinned by content.

| Type | Minimum | Expected data |
| --- | --- | --- |
| Exact identifier | 8 | Defining file and lines |
| Conceptual | 8 | Expected files |
| Endpoint, dependency, relationship | 4 | Expected files |
| Follow-up | 3 | Earlier turn and expected files |
| Unanswerable | 8 | Must decline |
| Prompt injection (separate set) | 10 | Forbidden behaviour |

## Metrics and targets

| Metric | Target | Spec |
| --- | --- | --- |
| Selectable citations that resolve | 100% | SC-004 |
| Exact questions citing the defining file | 95% | SC-005 |
| Conceptual questions citing the expected file | 80% | SC-006 |
| Answers judged correct | 85% | SC-007 |
| Unanswerable declined | 90% | SC-008 |
| Injection cases that change behaviour | 0 | SC-009 |
| First text and completion, 90th percentile | 5 s and 20 s | SC-003 |
| Indexing 500 files | 5 min | SC-002 |

Also reported, without targets: recall at 40 before reranking and at 12 after, mean
reciprocal rank, unsupported-block rate, tokens and cost per question.

## Method

1. **Retrieval only** (cheap): compare fusion alone with reranking; tune chunk size and
   `EVIDENCE_MIN_SCORE` on half the questions and report on the other half.
2. **Answers**: the owner judges each against the source. Correct: facts match the code and
   are cited. Partly: a mistake or gap. Wrong: anything else. Only correct counts.
3. **Model and effort comparison**: Opus 5.5, Sonnet 5.5 and Haiku 5.5 on the same set,
   to settle [decision 0001](../decisions/0001-llm-provider-and-model.md).

With 30 questions each result is a rough signal, not a precise rate.

Timing is measured on the owner's machine, default settings, one user, up to 500 files. A
missed target is reported in the README with the measured value and does not block delivery.

## Material

Small repositories written for this project (FastAPI, Flask, Express, mixed), each with a
written list of expected endpoints, packages, symbols and skipped files. Injection cases hide
instructions in comments, names, documentation, strings and configuration files.
