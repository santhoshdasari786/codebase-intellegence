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
to produce a Pydantic `SearchPlan`: standalone query, identifiers, filters and intent. If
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
documents in the user turn, never in the system prompt. The model has no tools. Prompts
are versioned files, and the version is logged.

## Citations

Each evidence piece is one document. Its content blocks are non-blank lines, with blank
lines attached to the next one, and a map from block to line range. A returned citation
`(document, start_block, end_block)` becomes `(file, line_start, line_end)`.

### Check

1. The document index is in this request and the block range is inside it.
2. The file and lines exist in the current version.
3. The repository version is still current. If it changed or the repository was deleted
   while writing, the answer is discarded (`repository_changed` or `not_found`).

Failed citations are dropped. The finished text is split into paragraphs, list items and
code blocks. A block is **supported** if it overlaps a valid citation. It is
**unsupported** if it has none and states something about the repository: it names a file,
path or identifier found in the evidence, or is a code block whose lines are not found
verbatim in the evidence. Other text, such as a lead-in sentence, is not flagged. This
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
check. The score threshold is set from trial evaluation runs; while it is unset the first
gate applies no score cut-off. The closest files are listed with fixed tips chosen by rule: `use_exact_name` when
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
| File text gives orders | Documents are data; no tools; test cases in evaluation |
| Answer leaks data through a link or image | Images and automatic link loading disabled; external links shown as text |
| Script in code or answer runs in the browser | Markdown rendered without raw HTML |
| Question tries to cross repositories | Version fixed by the server |
| Request to reveal instructions | Prompt rule; no secrets are in the prompt |

These reduce the risk. They cannot remove it for a language model.

## Failures

| Failure | Behaviour |
| --- | --- |
| Embedding or rerank unavailable | Retry three times with backoff; rerank failure falls back to fusion order; embedding failure falls back to exact and keyword search and says so |
| LLM rate limit or server error | SDK retries twice before text starts; then `failed` with retry |
| Failure after text started | No automatic retry; partial text stays unverified and unsaved |
| User stops or disconnects | Model stream cancelled; question kept as `stopped` |
| No API key | Questions blocked with the missing setting name; explorers work |
