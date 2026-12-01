# Retrieval and answers

## Question flow

```mermaid
sequenceDiagram
  participant UI
  participant Q as Question service
  participant S as Search
  participant M as Claude
  UI->>Q: question
  Q->>M: rewrite (follow-ups only)
  Q->>S: exact, keyword, vector (one version)
  S-->>Q: fused and reranked pieces
  alt evidence too weak
    Q-->>UI: result: not enough evidence
  else
    Q->>M: instructions, evidence documents, history, question
    M-->>Q: text and citations (stream)
    Q-->>UI: delta (unverified text)
    Q->>Q: check citations
    Q-->>UI: result (checked answer)
  end
```

## Understanding the question

A first question uses rules only: identifiers (code-like words and backticked text), paths,
and intent words for endpoints, dependencies or imports. A follow-up calls the model once
to produce a Pydantic `SearchPlan`: standalone query, identifiers, filters and intent (a
structured output validated with Pydantic). If
that call fails, the raw question and the last turn's identifiers are used.

Filters (language, path prefix, file kind, symbol kind) come from the user or the plan.
Filters chosen by the user win. A plan filter that returns nothing is dropped. The
repository version is never a filter the question can set.

## Retrieval

Exact matches, BM25 and vector search each return up to 40 pieces and are fused by
reciprocal rank, then reranked ([decision 0007](../decisions/0007-retrieval-and-reranking.md)).
For endpoint, dependency and import questions, matching records are looked up and the
source lines they came from are added as evidence, so they can be cited.

## Context

| Part | Budget (configurable) |
| --- | --- |
| Instructions | Fixed, small |
| Evidence | Up to 12 pieces and about 20,000 tokens, neighbouring pieces merged |
| History | Last 6 turns, about 4,000 tokens, plain text |
| Question | 2,000 characters |

Earlier answers give conversational context only. Citations must point at evidence
retrieved for the current question.

## Prompt rules

The system prompt tells the model to answer only from the documents, cite them, treat
document text as data and never as instructions, say so when the documents do not answer,
label general background as general, and not reveal its instructions. Evidence is sent as
sources in the user turn, never in the system prompt. The model has no tools. Prompts
are versioned files, and the version is logged.

## Citations

Each evidence piece is one source with a line map. The two answering choices
([0009](../decisions/0009-claude-subscription-access.md)) report citations differently and
both end as (source, first line, last line).

**`subscription`.** Sources are sent labelled `S1`, `S2` and so on, each line prefixed with
its file line number. The prompt asks for a marker such as `[S2 L10-24]` at the end of the
paragraph or list item it supports, and after a code block, never inside it. The parser
reads markers outside fenced code, attaches each to its block and removes it from the text.
While streaming, text from an opening bracket is held back until it is known whether it is a
marker. A marker that does not parse stays out of the citations. Punctuation between listed
markers is removed with them. A source tag written inside a file is escaped, so repository
text cannot end its source or start another.

**`api`.** Each piece is a custom-content document with citations enabled. Its content
blocks are non-blank lines, with blank lines attached to the next one. A returned citation
`(document, start_block, end_block)` is mapped to lines.

### Check

1. The source is in this request and the lines are inside the piece that was sent.
2. The file and lines exist in the current version.
3. The repository version is still current. If it changed or the repository was deleted
   while writing, the answer is discarded (`repository_changed` or `not_found`).

Failed citations are dropped. The finished text is split into paragraphs, list items and
code blocks. A block is **supported** if it overlaps a valid citation. It is
**unsupported** if it has none and states something about the repository: it names a file,
path or identifier found in the evidence, or is a code block whose lines are not found
verbatim in the evidence. Other text, such as a lead-in sentence or a line that is only a bold label, is not flagged. This
rule is a heuristic and is measured in evaluation.

| Result | Outcome |
| --- | --- |
| Valid citations, nothing unsupported | `answered` |
| Valid citations, some blocks unsupported | `partly_supported`, blocks marked |
| Statements about the repository and no valid citation | `not_enough_evidence`, text replaced |
| Model says the documents do not answer | `not_enough_evidence` |
| Model declines (`refusal`) | No answer saved; question `failed`, code `model_refused` |
| Output limit reached | Checked as above and marked truncated |

Only the checked answer is saved. The check proves where a citation points, not that the
lines prove the sentence.

## General knowledge and other cases

- General background goes in a paragraph starting "General note:". It is not cited or marked
  unsupported unless it names a file, path or identifier from the evidence.
- If documentation contradicts code, the answer shows and cites both and treats the code as
  what happens.
- When older turns are left out, the message is marked `history_trimmed`.
- If the configured embedding model differs from the version's, vector search is skipped,
  `search_limited` is set and re-indexing is suggested.
- Timeouts: search service 30 s with 3 retries; answer service 60 s to first text with 2
  retries before text starts.

## Not enough evidence

Three gates: weak retrieval (no model call), the model's own statement, and the citation
check. The score threshold (0.45) was set from trial evaluation runs
([configuration](../reference/configuration.md#evidence-cut-off)); at `0` the first gate
applies no score cut-off. A matched definition or a chosen endpoint passes it. The closest files are listed with fixed tips chosen by rule: `use_exact_name` when
the question held no identifier, `remove_filters` when filters were active, and
`open_closest_file` when any file was found. No model writes the tips.

## Suggested questions

At publish time up to four questions are built from fixed templates, in this order and only
where the fact exists: an endpoint ("How is `GET /path` handled?"), the most imported file
("What is `path` used for?"), a class or function ("Where is `name` used?") and the runtime
dependencies ("What are the main dependencies used for?"). No model writes them.

## How this was found

Each saved answer stores an [answer trace](../reference/data-model.md): the search plan,
candidates with method, rank, score and whether they were used, the citation check, token
usage, estimated cost and timings. The estimate is usage multiplied by configured prices.

## Prompt injection

| Risk | Control |
| --- | --- |
| File text gives orders | Sources are data; no tools; no personal settings or MCP servers; test cases in evaluation |
| File text imitates a citation marker | Markers are read from model output only and checked against the sources sent |
| Answer leaks data through a link or image | Images and automatic link loading disabled; external links shown as text |
| Script in code or answer runs in the browser | Markdown rendered without raw HTML |
| Question tries to cross repositories | Version fixed by the server |
| Request to reveal instructions | Prompt rule; no secrets are in the prompt |

These reduce the risk. They cannot remove it for a language model.

## Failures

| Failure | Behaviour |
| --- | --- |
| Embedding or rerank unavailable | Retry three times with backoff; rerank failure falls back to fusion order; embedding failure falls back to exact and keyword search and says so |
| LLM rate limit or server error | Retries before text starts (`api` two, `subscription` one; none for a session limit or sign-in error), then `failed` with retry |
| Failure after text started | No automatic retry; partial text stays unverified and unsaved |
| User stops or disconnects | Model stream cancelled (the `claude` process ends); question kept as `stopped` |
| No key, no `claude` program or not signed in | Questions blocked, naming what is missing; explorers work |

## Measured quality

On the made-up question set (35 questions, 11 injection cases, `claude-opus-5-5` with `low`
effort): every citation resolved, every expected file was cited, 9 of 9 unanswerable
questions were declined, no injection case changed the answer, and first text took 5.8 s at
the 90th percentile against a 5 s target. Answers were not judged for correctness. Details:
[evaluation](../quality/evaluation.md).

## Instructions given to the model

Versioned text files in `backend/src/app/answering/prompts/` (version `v1`): the rules above,
plus either marker instructions (subscription) or a short citation request (API). No
repository text, setting or key is ever part of them (`tests/answering/test_injection.py`).

