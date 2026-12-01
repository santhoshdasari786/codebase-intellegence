# US2: ask questions and get cited answers

**State on 2026-12-01: in progress.** The backend works through the API. The chat screen
comes in phase 7.

## Built

| Part | Behaviour |
| --- | --- |
| Pieces and search data (phase 5) | Split along functions, classes and headings with exact lines; embedded with Voyage; vector and keyword indexes limited to one version |
| Planning | A first question uses rules; a follow-up is rewritten by one model call, with a rule fallback |
| Search | Exact names, keyword and vector results fused and reranked, with facts for endpoint, package and import questions |
| Evidence gate | Below `EVIDENCE_MIN_SCORE` (0.45) the model is not called, unless a definition or chosen endpoint matched |
| Context | Numbered sources with line numbers; recent turns within a budget; versioned instructions |
| Answering | Claude by subscription or API, streamed as unverified text |
| Citation check | Citations must lie inside the sources sent and the current version; uncited claims are marked; an answer with no valid citation is replaced by "not enough evidence" |
| Failures | Stop, retry, timeouts, a declined or shortened answer, a changed or deleted repository, shutdown |
| Record | Each saved answer keeps what was searched and used, token counts, a cost estimate and timings |

## Choices made while building

- A source tag written inside repository text is escaped, so a file cannot close its own
  source or open another.
- The word the model uses to decline is held back from the live text.
- Punctuation between listed source markers is removed with them. Testing showed an
  answer ending in `,,,,,` without this.
- Closing the connection stops the answer. On a stop signal, open answers end with an
  error event before the server begins to shut down.

## Tests

- `backend/tests/retrieval/`: planner, exact, keyword, vector, fusion, filters, isolation
  and the gate.
- `backend/tests/providers/`: both answering adapters (the subscription one against a
  stand-in `claude` program) and reranking.
- `backend/tests/answering/`: markers, context, citation check, injection controls and
  the question service.
- `backend/tests/api/test_conversations.py`: routes, event order and errors.
- `backend/tests/evals/test_scoring.py` and `core/test_shutdown.py`.
- In a container with real services: questions, a follow-up, a declined question, stop,
  retry, a second question while writing, restart and delete during an answer, and one
  trace id from planning to the citation check in the logs.

The tests for the conversation service, question service, routes and recovery were
written after that code, not before it. The rest were written first or alongside.

## Measured

See [evaluation](../quality/evaluation.md#first-results).

## Not done yet

- The chat screen, source viewer links and the "How this was found" view (phase 7).
- Answers have not been judged for correctness.
- Not tried with real services: the API key route, a declined answer, an output limit
  and a failing search service during a question. These are covered by unit tests only.
