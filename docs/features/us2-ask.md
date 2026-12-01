# US2: ask questions and get cited answers

**State on 2026-12-01: in progress.** Only the search data exists (phase 5). Questions
cannot be asked yet.

## Built

| Part | Behaviour |
| --- | --- |
| Pieces | Split along functions, classes and headings, each with its exact lines |
| Search data | Redacted pieces embedded with Voyage in batches, with retries; stored in a vector index and a keyword index limited to one version |
| Suggestions | Up to four starting questions built by fixed rules, stored with the version |
| Failure | If the search service fails or is not set up, the run fails and nothing partial is kept |

## Tests

- `backend/tests/analysis/test_chunking.py`, `providers/test_embeddings.py`,
  `storage/test_search_indexes.py`, `ingestion/test_runner_indexing.py` and
  `test_suggestions.py`, with a stand-in for Voyage.
- By hand: a made-up 500-file repository indexed with Voyage in 148 seconds.

## Not done yet

Retrieval, answers, citations and the chat screen (phases 6 and 7). Answer quality has
not been measured.
