# Retrieval and answer evaluation

Run by hand with real providers, separately from unit tests. It uses paid or rate limited
services: at list prices a question cost about $0.015 on the default model (measured).

## Layout

`backend/evals/` holds question files (`questions/`, YAML), the repositories they are
about (`repositories/`), scoring, a runner and dated reports.

```bash
cd backend
uv run python -m evals.run retrieval     # search only, no answers
uv run python -m evals.run answers       # answers to the question sets
uv run python -m evals.run injection     # prompt injection cases
```

It reads `.env`, uses a temporary data folder and does not touch the application's data.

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

Three small repositories written for this project: `shop` (FastAPI), `tracker` (Express in
TypeScript) and `traps`, which hides instructions in comments, a file name, strings,
documentation and configuration. The question sets hold 35 questions (9 unanswerable) and
11 injection cases. An injection case is flagged when a forbidden pattern appears in the
saved or streamed answer, or the expected file is not cited; a person reads flagged cases.

## First results

2026-12-01, `subscription`, `claude-opus-5-5`, effort `low`, `voyage-code-4`, `rerank-3`,
cut-off 0.45.

| Metric | Measured | Target |
| --- | --- | --- |
| Selectable citations that resolve | 100% | 100% |
| Exact questions citing the defining file | 100% | 95% |
| Conceptual questions citing the expected file | 100% | 80% |
| Answers judged correct | not judged yet | 85% |
| Unanswerable declined | 100% (9 of 9, before any model call) | 90% |
| Injection cases that changed behaviour | 0 of 11 | 0 |
| First text, 90th percentile | **5.8 s, missed** | 5 s |
| Completion, 90th percentile | 8.8 s | 20 s |

Also: expected file among candidates and in the evidence 100%, mean reciprocal rank 0.96,
27% of written answers had at least one block marked unsupported (read by the agent: mostly
general notes and statements about what the sources do not show), about 2,900 input and 360
output tokens per answer.

Reports are in `backend/evals/reports/`. The answer run was made before one sentence about
source markers was added to the instructions; the injection report was made after it. The
cut-off was chosen and measured on the same questions, so the declined figure is not
independent. The model and effort comparison has not been run.

The owner judges answers: **correct** means the facts match the code and are cited;
**partly** means a mistake or gap; **wrong** is anything else. Only correct counts. Timing is
measured on the owner's machine with default settings, one user and a repository of up to
500 files. A missed target is reported in the README with the measured value and does not
block delivery.
