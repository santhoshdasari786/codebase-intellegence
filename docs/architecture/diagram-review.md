# Review of the planning sketches

Four sketches were made before the technical plan. They were checked against the plan and
specification on 2026-12-01. Their overall flow holds. The details below were out of
date or missing, so the diagrams in the [HLD](overview.md), [stages](stages.md) and
low-level designs replace them. The sketches are kept unchanged as a record.

## Big picture

![Planning sketch: high-level design](../assets/planning/01-hld.png)

| Finding | Resolution |
| --- | --- |
| Website, front door, reading, answering and swappable tools | Holds |
| Models and search index "not chosen yet" | Now decided in [decisions](../decisions/index.md) |
| No background worker or reranker | Added |
| Code copy, notebook and search index shown as three stores | One SQLite file; the temporary code copy is deleted |

## Reading the code

![Planning sketch: ingestion](../assets/planning/02-lld-ingestion.png)

| Finding | Resolution |
| --- | --- |
| Safety, filtering, secrets, parsing, pieces, switch-over | Holds |
| Screen stages differ from the plan's job stages | One list of stages in [repositories and jobs](lld/repositories-jobs.md) |
| "Or you cancelled" | Later stage; deleting stops a run for now |
| Switch-over could not fail | Publishing is one transaction and can fail safely |

## Answering a question

![Planning sketch: query](../assets/planning/03-lld-query.png)

| Finding | Resolution |
| --- | --- |
| Picks one search method | Exact, keyword and meaning always run; facts are added by intent |
| No keyword search or reranking | Added |
| One check for enough proof | Three: weak search, model statement, citation check |
| No streaming, unverified text or partly supported answers | Added |
| Suggests another way | In the specification as fixed tips |
| Records cost | In the specification (FR-049) |

## What is remembered

![Planning sketch: data and actions](../assets/planning/04-lld-data-api.png)

| Finding | Resolution |
| --- | --- |
| Source link points to a file | Citations keep their own copy so history survives a re-index |
| Working-out per message | In the specification as the answer trace (FR-048) |
| Rename chats | In the specification (FR-041) |
| Cancel progress | Later stage |
| Vectors, keyword index and skip reasons not shown | In the [data model](../reference/data-model.md) |
